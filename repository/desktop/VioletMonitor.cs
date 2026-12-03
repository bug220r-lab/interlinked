using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace VioletMonitor
{
    internal sealed class MonitorWindow : Form
    {
        private const int SourceSize = 480;
        private const int MaxFrameBytes = 691136;
        internal static readonly TimeSpan FrameLifetime = TimeSpan.FromSeconds(5);
        private readonly Func<string, CancellationToken, Task<HttpResponseMessage>> requestFrame;
        private readonly MenuStrip menu = new MenuStrip();
        private readonly ContextMenuStrip context = new ContextMenuStrip();
        private readonly MonitorPanel surface = new MonitorPanel();
        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 33 };
        private readonly Stopwatch clock = Stopwatch.StartNew();
        // Only one request can own this buffer. The extra byte detects an overlong body.
        private readonly byte[] jpegBytes = new byte[MaxFrameBytes + 1];
        private CancellationTokenSource activeRequest;
        private long nextPoll;
        private Bitmap frame;
        private Bitmap outputRaster;
        private bool rasterDirty;
        private bool ready;
        private bool closing;
        private Rectangle windowBounds;
        private FormWindowState priorState;

        internal bool FullScreen { get; private set; }
        internal bool PreserveAspect { get; private set; }
        internal int RenderHeight { get; private set; }
        internal Size OutputSize { get { return new Size(RenderHeight * 16 / 9, RenderHeight); } }
        internal Size RasterSize { get { return outputRaster == null ? Size.Empty : outputRaster.Size; } }
        internal string FrameTag { get; private set; }
        internal string FrameStatus { get; private set; }
        internal DateTimeOffset? FrameObservedAt { get; private set; }
        internal bool HasLiveFrame
        {
            get { return frame != null && FrameObservedAt.HasValue && IsFresh(FrameObservedAt.Value); }
        }

        internal MonitorWindow(Func<string, CancellationToken, Task<HttpResponseMessage>> requestFrame)
        {
            if (requestFrame == null) throw new ArgumentNullException("requestFrame");
            this.requestFrame = requestFrame;
            FrameStatus = "Waiting";
            surface.AccessibleName = "Cooler mirror";
            surface.AccessibleRole = AccessibleRole.Graphic;
            surface.AccessibleDescription = "Waiting for a cooler frame";
            Text = "Violet Web Monitor  ·  INTERLINKED";
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            var screen = Screen.FromPoint(Cursor.Position);
            var area = screen.WorkingArea;
            RenderHeight = screen.Bounds.Width >= 2560 && screen.Bounds.Height >= 1440 ? 1440 : 1080;
            int height = Math.Max(180, Math.Min(810, Math.Min(area.Height * 3 / 4, area.Width * 9 / 20)));
            menu.GripStyle = ToolStripGripStyle.Hidden;
            var view = new ToolStripMenuItem("&View");
            AddViewItems(view.DropDownItems);
            menu.Items.Add(view);
            menu.Items.Add("Full screen", null, delegate { ToggleFullScreen(); });
            menu.Items.Add(new ToolStripLabel { Name = "resolution" });
            AddViewItems(context.Items);
            surface.Name = "monitorSurface";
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
            UpdateLabels();
            timer.Tick += OnTick;
            ready = true;
            Shown += delegate { UpdatePolling(); };
            VisibleChanged += delegate { UpdatePolling(); };
            Resize += delegate { UpdatePolling(); };
        }

        private void AddViewItems(ToolStripItemCollection items)
        {
            var hd = new ToolStripMenuItem("1920 × 1080   ·   Full HD", null, delegate { SetResolution(1080); });
            hd.Name = "hd"; hd.ShortcutKeyDisplayString = "1";
            var qhd = new ToolStripMenuItem("2560 × 1440   ·   QHD", null, delegate { SetResolution(1440); });
            qhd.Name = "qhd"; qhd.ShortcutKeyDisplayString = "2";
            var stretch = new ToolStripMenuItem("Stretch to 16:9", null, delegate { SetPreserveAspect(false); });
            stretch.Name = "stretch";
            var fit = new ToolStripMenuItem("Fit original proportions", null, delegate { SetPreserveAspect(true); });
            fit.Name = "fit";
            var full = new ToolStripMenuItem("Toggle full screen", null, delegate { ToggleFullScreen(); });
            full.ShortcutKeyDisplayString = "F11";
            items.AddRange(new ToolStripItem[] { hd, qhd, new ToolStripSeparator(), stretch, fit, new ToolStripSeparator(), full });
        }

        private void UpdateLabels()
        {
            var view = (ToolStripMenuItem)menu.Items[0];
            foreach (var items in new[] { view.DropDownItems, context.Items })
            {
                ((ToolStripMenuItem)items["hd"]).Checked = RenderHeight == 1080;
                ((ToolStripMenuItem)items["qhd"]).Checked = RenderHeight == 1440;
                ((ToolStripMenuItem)items["stretch"]).Checked = !PreserveAspect;
                ((ToolStripMenuItem)items["fit"]).Checked = PreserveAspect;
            }
            menu.Items["resolution"].Text = RenderHeight == 1440 ? "2560 × 1440" : "1920 × 1080";
        }

        internal void SetResolution(int height)
        {
            if (height != 1080 && height != 1440) throw new ArgumentOutOfRangeException("height");
            if (RenderHeight != height) rasterDirty = true;
            RenderHeight = height;
            var area = Screen.FromControl(this).WorkingArea;
            // Pick a native-size window when the desktop has room for its border and menu.
            // Maximized and full-screen views always fill the selected screen.
            if (!FullScreen && WindowState == FormWindowState.Normal)
            {
                int menuHeight = menu.PreferredSize.Height;
                int maxWidth = area.Width - (Width - ClientSize.Width);
                int maxHeight = area.Height - (Height - ClientSize.Height) - menuHeight;
                int h = Math.Max(1, Math.Min(height, Math.Min(maxHeight, maxWidth * 9 / 16)));
                ClientSize = new Size(h * 16 / 9, h + menuHeight);
                Location = new Point(Math.Max(area.Left, Math.Min(Left, area.Right - Width)),
                    Math.Max(area.Top, Math.Min(Top, area.Bottom - Height)));
            }
            UpdateLabels();
            surface.Invalidate();
        }

        internal void SetPreserveAspect(bool enabled)
        {
            if (PreserveAspect == enabled) return;
            PreserveAspect = enabled;
            rasterDirty = true;
            UpdateLabels();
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

        internal static Rectangle FrameDestination(Size available, bool preserveAspect)
        {
            if (available.Width <= 0 || available.Height <= 0) return Rectangle.Empty;
            double aspect = preserveAspect ? 1 : 16.0 / 9;
            int w = Math.Min(available.Width, (int)Math.Round(available.Height * aspect));
            int h = Math.Min(available.Height, (int)Math.Round(available.Width / aspect));
            return new Rectangle((available.Width - w) / 2, (available.Height - h) / 2, w, h);
        }

        private bool CanPoll
        {
            get { return ready && !closing && IsHandleCreated && Visible && WindowState != FormWindowState.Minimized; }
        }

        private void UpdatePolling()
        {
            if (closing || !ready) return;
            if (CanPoll)
            {
                if (!timer.Enabled) { nextPoll = 0; timer.Start(); }
            }
            else
            {
                timer.Stop();
                if (activeRequest != null) activeRequest.Cancel();
                ClearFrame("Waiting");
            }
        }

        private async void OnTick(object sender, EventArgs e)
        {
            if (!CanPoll) return;
            if (frame != null && !HasLiveFrame) ClearFrame("Stale");
            if (activeRequest == null && clock.ElapsedMilliseconds >= nextPoll) await PollFrameAsync();
        }

        private static bool IsFresh(DateTimeOffset observed)
        {
            TimeSpan age = DateTimeOffset.UtcNow - observed;
            return age >= TimeSpan.Zero && age <= FrameLifetime;
        }

        private void ClearFrame(string status)
        {
            bool changed = frame != null || FrameStatus != status;
            if (frame != null) { frame.Dispose(); frame = null; }
            FrameTag = null;
            FrameObservedAt = null;
            FrameStatus = status;
            if (changed) surface.AccessibleDescription = "Cooler frame: " + status;
            if (changed && !closing) surface.Invalidate();
        }

        private static bool ReadStamp(HttpResponseMessage response, out string tag, out DateTimeOffset observed)
        {
            observed = default(DateTimeOffset);
            tag = null;
            var etag = response.Headers.ETag;
            long sequence;
            if (etag == null || etag.IsWeak || etag.Tag.Length < 3 || etag.Tag[0] != '"' ||
                etag.Tag[etag.Tag.Length - 1] != '"' ||
                !Int64.TryParse(etag.Tag.Substring(1, etag.Tag.Length - 2), NumberStyles.None,
                    CultureInfo.InvariantCulture, out sequence) || sequence <= 0) return false;
            IEnumerable<string> values;
            if (!response.Headers.TryGetValues("X-INTERLINKED-Frame-Observed-At", out values)) return false;
            string stamp = null;
            foreach (string value in values)
            {
                if (stamp != null) return false;
                stamp = value;
            }
            if (stamp == null || !DateTimeOffset.TryParseExact(stamp,
                new[] { "yyyy-MM-dd'T'HH:mm:ss.FFFFFFF'Z'", "yyyy-MM-dd'T'HH:mm:ss.FFFFFFFzzz" },
                CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out observed) ||
                observed.Offset != TimeSpan.Zero) return false;
            tag = etag.Tag;
            return true;
        }

        internal async Task PollFrameAsync()
        {
            if (!CanPoll || activeRequest != null) return;
            var pending = new CancellationTokenSource();
            activeRequest = pending;
            pending.CancelAfter(TimeSpan.FromSeconds(2));
            string requestedTag = FrameTag;
            try
            {
                using (var response = await requestFrame(requestedTag, pending.Token))
                {
                    pending.Token.ThrowIfCancellationRequested();
                    if (response.StatusCode == HttpStatusCode.ServiceUnavailable)
                    {
                        ClearFrame("Waiting");
                        return;
                    }
                    if (response.StatusCode != HttpStatusCode.OK && response.StatusCode != HttpStatusCode.NotModified)
                        throw new InvalidDataException("Frame unavailable.");
                    string tag;
                    DateTimeOffset observed;
                    if (!ReadStamp(response, out tag, out observed)) throw new InvalidDataException("Invalid frame metadata.");
                    if (!IsFresh(observed)) { ClearFrame("Stale"); return; }
                    if (response.StatusCode == HttpStatusCode.NotModified)
                    {
                        // Only the original frame observation determines its lifetime.
                        if (tag != requestedTag || frame == null || FrameTag != tag || FrameObservedAt != observed)
                            throw new InvalidDataException("Frame confirmation differs from the displayed frame.");
                        return;
                    }
                    if (response.Content == null || response.Content.Headers.ContentType == null ||
                        !String.Equals(response.Content.Headers.ContentType.MediaType, "image/jpeg", StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Unexpected frame format.");
                    if (frame != null && tag == FrameTag)
                    {
                        if (FrameObservedAt != observed)
                            throw new InvalidDataException("Repeated frame changed its observation time.");
                        return;
                    }
                    using (pending.Token.Register(response.Dispose))
                    {
                        Bitmap image = await DecodeFrameAsync(response.Content, pending.Token);
                        try
                        {
                            pending.Token.ThrowIfCancellationRequested();
                            if (!IsFresh(observed)) { ClearFrame("Stale"); return; }
                            if (frame != null) frame.Dispose();
                            frame = image;
                            rasterDirty = true;
                            image = null;
                        }
                        finally { if (image != null) image.Dispose(); }
                    }
                    FrameTag = tag;
                    FrameObservedAt = observed;
                    if (FrameStatus != "Live") surface.AccessibleDescription = "Live 480 × 480 cooler frame";
                    FrameStatus = "Live";
                    surface.Invalidate();
                }
            }
            catch (Exception)
            {
                if (CanPoll) ClearFrame("Unavailable");
            }
            finally
            {
                activeRequest = null;
                pending.Dispose();
                nextPoll = clock.ElapsedMilliseconds + (frame == null ? 250 : 0);
            }
        }

        private async Task<Bitmap> DecodeFrameAsync(HttpContent content, CancellationToken token)
        {
            long? declared = content.Headers.ContentLength;
            if (declared.HasValue && (declared.Value < 4 || declared.Value > MaxFrameBytes))
                throw new InvalidDataException("Frame length is outside cooler bounds.");
            int length = 0;
            using (var input = await content.ReadAsStreamAsync())
            {
                while (length < jpegBytes.Length)
                {
                    int received = await input.ReadAsync(jpegBytes, length,
                        Math.Min(65536, jpegBytes.Length - length), token);
                    if (received == 0) break;
                    length += received;
                }
            }
            token.ThrowIfCancellationRequested();
            if (length > MaxFrameBytes || (declared.HasValue && declared.Value != length) ||
                !HasCoolerDimensions(jpegBytes, length))
                throw new InvalidDataException("Expected a bounded 480 × 480 JPEG.");
            using (var bytes = new MemoryStream(jpegBytes, 0, length, false))
            using (var decoded = Image.FromStream(bytes, false, true))
            {
                if (decoded.Width != SourceSize || decoded.Height != SourceSize ||
                    decoded.RawFormat.Guid != System.Drawing.Imaging.ImageFormat.Jpeg.Guid)
                    throw new InvalidDataException("Expected a 480 × 480 JPEG.");
                return new Bitmap(decoded);
            }
        }

        // Check dimensions before GDI+ allocates/decompresses the image.
        private static bool HasCoolerDimensions(byte[] data, int length)
        {
            if (length < 12 || data[0] != 0xff || data[1] != 0xd8 ||
                data[length - 2] != 0xff || data[length - 1] != 0xd9) return false;
            int offset = 2;
            while (offset < length && data[offset] == 0xff)
            {
                while (offset < length && data[offset] == 0xff) offset++;
                if (offset + 3 > length) return false;
                int marker = data[offset++];
                int segmentSize = (data[offset] << 8) | data[offset + 1];
                if (segmentSize < 2 || segmentSize > length - offset) return false;
                if (marker == 0xc0 || marker == 0xc1 || marker == 0xc2)
                    return segmentSize >= 8 && ((data[offset + 3] << 8) | data[offset + 4]) == SourceSize &&
                        ((data[offset + 5] << 8) | data[offset + 6]) == SourceSize;
                if (marker == 0xda || marker == 0xd9) return false;
                offset += segmentSize;
            }
            return false;
        }

        private void RefreshRaster()
        {
            if (outputRaster == null || outputRaster.Size != OutputSize)
            {
                if (outputRaster != null) outputRaster.Dispose();
                outputRaster = new Bitmap(OutputSize.Width, OutputSize.Height, System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
                rasterDirty = true;
            }
            if (!rasterDirty) return;
            using (var g = Graphics.FromImage(outputRaster))
            {
                g.CompositingMode = CompositingMode.SourceCopy;
                g.Clear(Color.Black);
                g.InterpolationMode = InterpolationMode.Bilinear;
                g.PixelOffsetMode = PixelOffsetMode.Half;
                g.DrawImage(frame, FrameDestination(outputRaster.Size, PreserveAspect));
            }
            rasterDirty = false;
        }

        private void PaintMonitor(object sender, PaintEventArgs args)
        {
            var g = args.Graphics;
            g.Clear(Color.Black);
            var rect = FrameDestination(surface.ClientSize, false);
            if (rect.IsEmpty) return;
            if (HasLiveFrame)
            {
                RefreshRaster();
                if (rect.Size == outputRaster.Size)
                    g.DrawImageUnscaled(outputRaster, rect.Location);
                else
                {
                    g.InterpolationMode = InterpolationMode.Bilinear;
                    g.PixelOffsetMode = PixelOffsetMode.Half;
                    g.DrawImage(outputRaster, rect);
                }
                return;
            }
            string message = FrameStatus == "Stale" || frame != null ? "Cooler frame expired. Waiting for a live frame."
                : FrameStatus == "Unavailable" ? "Cooler preview unavailable. Retrying." : "Waiting for the cooler preview…";
            TextRenderer.DrawText(g, message, SystemFonts.MessageBoxFont, rect, Color.Gainsboro,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.WordBreak);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && !closing)
            {
                closing = true;
                timer.Dispose();
                if (activeRequest != null) activeRequest.Cancel();
                ClearFrame("Waiting");
                if (outputRaster != null) { outputRaster.Dispose(); outputRaster = null; }
                context.Dispose();
            }
            base.Dispose(disposing);
        }

        private sealed class MonitorPanel : Panel
        {
            internal MonitorPanel() { DoubleBuffered = true; ResizeRedraw = true; }
        }
    }
}
