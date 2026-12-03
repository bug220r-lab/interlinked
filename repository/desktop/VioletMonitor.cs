using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace VioletMonitor
{
    internal static class Program
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        private static void Main()
        {
            try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
            catch (EntryPointNotFoundException) { SetProcessDPIAware(); }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string feed = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "INTERLINKED", "MASTER-status", "snapshot.json");
            string atlas = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                "Documents", "MSI-Project-Library", "INTERLINKED-Desktop", "Violet.png");
            using (var window = new MonitorWindow(feed, atlas)) Application.Run(window);
        }
    }

    internal sealed class MonitorWindow : Form
    {
        private readonly string feed;
        private readonly MonitorScene scene;
        private readonly MenuStrip menu = new MenuStrip();
        private readonly ContextMenuStrip context = new ContextMenuStrip();
        private readonly MonitorPanel surface = new MonitorPanel();
        private readonly Timer timer = new Timer { Interval = 33 };
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private double nextRead;
        private MonitorData data;
        private Bitmap frame;
        private int renderHeight;
        private Rectangle windowBounds;
        private FormWindowState priorState;
        internal bool FullScreen { get; private set; }
        internal int RenderHeight { get { return renderHeight; } }

        internal MonitorWindow(string feedPath, string atlasPath)
        {
            feed = feedPath;
            scene = new MonitorScene(atlasPath);
            Text = "Violet Web  ·  INTERLINKED";
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            var screen = Screen.FromPoint(Cursor.Position);
            var area = screen.WorkingArea;
            renderHeight = screen.Bounds.Width >= 2560 && screen.Bounds.Height >= 1440 ? 1440 : 1080;
            int height = Math.Max(180, Math.Min(810, Math.Min(area.Height * 3 / 4, area.Width * 9 / 20)));
            menu.GripStyle = ToolStripGripStyle.Hidden;
            var view = new ToolStripMenuItem("&View");
            AddViewItems(view.DropDownItems);
            menu.Items.Add(view);
            menu.Items.Add("Full screen", null, delegate { ToggleFullScreen(); });
            menu.Items.Add(new ToolStripLabel { Name = "resolution" });
            AddViewItems(context.Items);
            surface.Dock = DockStyle.Fill;
            surface.BackColor = Color.Black;
            surface.ContextMenuStrip = context;
            surface.Paint += PaintMonitor;
            surface.DoubleClick += delegate { ToggleFullScreen(); };
            Controls.Add(surface);
            Controls.Add(menu);
            MainMenuStrip = menu;
            ClientSize = new Size(height * 16 / 9, height + menu.PreferredSize.Height);
            Location = new Point(area.Left + (area.Width - Width) / 2, area.Top + (area.Height - Height) / 2);
            UpdateResolutionLabels();
            timer.Tick += delegate { if (WindowState != FormWindowState.Minimized) surface.Invalidate(); };
            Shown += delegate { timer.Start(); };
        }

        private void AddViewItems(ToolStripItemCollection items)
        {
            var hd = new ToolStripMenuItem("1920 × 1080   ·   Full HD", null, delegate { SetResolution(1080); });
            hd.Name = "hd"; hd.ShortcutKeyDisplayString = "1";
            var qhd = new ToolStripMenuItem("2560 × 1440   ·   QHD", null, delegate { SetResolution(1440); });
            qhd.Name = "qhd"; qhd.ShortcutKeyDisplayString = "2";
            var full = new ToolStripMenuItem("Toggle full screen", null, delegate { ToggleFullScreen(); });
            full.ShortcutKeyDisplayString = "F11";
            items.Add(hd); items.Add(qhd);
            items.Add(new ToolStripSeparator());
            items.Add(full);
        }

        private void UpdateResolutionLabels()
        {
            var view = (ToolStripMenuItem)menu.Items[0];
            foreach (var items in new[] { view.DropDownItems, context.Items })
            {
                ((ToolStripMenuItem)items["hd"]).Checked = renderHeight == 1080;
                ((ToolStripMenuItem)items["qhd"]).Checked = renderHeight == 1440;
            }
            menu.Items["resolution"].Text = renderHeight == 1440 ? "2560 × 1440" : "1920 × 1080";
        }

        internal void SetResolution(int height)
        {
            if (height != 1080 && height != 1440) throw new ArgumentOutOfRangeException("height");
            if (renderHeight == height) return;
            renderHeight = height;
            if (frame != null) { frame.Dispose(); frame = null; }
            UpdateResolutionLabels();
            surface.Invalidate();
        }

        internal void ToggleFullScreen()
        {
            if (!FullScreen)
            {
                var screen = Screen.FromControl(this);
                priorState = WindowState;
                windowBounds = priorState == FormWindowState.Normal ? Bounds : RestoreBounds;
                WindowState = FormWindowState.Normal;
                menu.Visible = false;
                FormBorderStyle = FormBorderStyle.None;
                Bounds = screen.Bounds;
                FullScreen = true;
            }
            else
            {
                FormBorderStyle = FormBorderStyle.Sizable;
                menu.Visible = true;
                Bounds = windowBounds;
                WindowState = priorState;
                FullScreen = false;
            }
            surface.Invalidate();
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys key)
        {
            switch (key)
            {
                case Keys.F11: ToggleFullScreen(); return true;
                case Keys.Escape: if (!FullScreen) break; ToggleFullScreen(); return true;
                case Keys.D1: case Keys.NumPad1: SetResolution(1080); return true;
                case Keys.D2: case Keys.NumPad2: SetResolution(1440); return true;
            }
            return base.ProcessCmdKey(ref msg, key);
        }

        internal static Rectangle Fit(Size available, Size source)
        {
            double scale = Math.Min((double)available.Width / source.Width, (double)available.Height / source.Height);
            int w = (int)Math.Round(source.Width * scale), h = (int)Math.Round(source.Height * scale);
            return new Rectangle((available.Width - w) / 2, (available.Height - h) / 2, w, h);
        }

        private void PaintMonitor(object sender, PaintEventArgs args)
        {
            double seconds = clock.Elapsed.TotalSeconds;
            if (data == null || seconds >= nextRead)
            {
                data = MonitorData.Read(feed, DateTime.UtcNow);
                nextRead = seconds + 1;
            }
            if (frame == null)
                frame = new Bitmap(renderHeight * 16 / 9, renderHeight, PixelFormat.Format32bppPArgb);
            using (var g = Graphics.FromImage(frame)) scene.Draw(g, new Rectangle(Point.Empty, frame.Size), data, seconds);
            var dest = Fit(surface.ClientSize, frame.Size);
            args.Graphics.Clear(Color.Black);
            if (dest.Size == frame.Size) args.Graphics.DrawImageUnscaled(frame, dest.Location);
            else
            {
                args.Graphics.InterpolationMode = InterpolationMode.HighQualityBilinear;
                args.Graphics.DrawImage(frame, dest);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                timer.Dispose();
                if (frame != null) frame.Dispose();
                scene.Dispose();
                context.Dispose();
            }
            base.Dispose(disposing);
        }

        private sealed class MonitorPanel : Panel
        {
            internal MonitorPanel()
            {
                DoubleBuffered = true;
                ResizeRedraw = true;
            }
        }
    }
}
