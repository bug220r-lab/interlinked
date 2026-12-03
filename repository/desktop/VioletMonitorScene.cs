using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;

namespace VioletMonitor
{
    internal sealed class MonitorScene : IDisposable
    {
        private const int Width = 1920;
        private const int Height = 1080;
        private const int ProjectPageSize = 5;
        private static readonly Color Ink = Color.FromArgb(18, 14, 25);
        private static readonly Color Panel = Color.FromArgb(34, 26, 44);
        private static readonly Color Edge = Color.FromArgb(91, 70, 108);
        private static readonly Color White = Color.FromArgb(247, 239, 252);
        private static readonly Color Muted = Color.FromArgb(195, 176, 205);
        private static readonly Color Magenta = Color.FromArgb(233, 119, 244);
        private static readonly Color Cyan = Color.FromArgb(110, 221, 239);
        private static readonly Color Amber = Color.FromArgb(251, 181, 108);
        private static readonly Color Green = Color.FromArgb(138, 220, 169);
        private static readonly Color Red = Color.FromArgb(255, 133, 145);
        private static readonly Color Subtle = Color.FromArgb(143, 124, 158);

        private readonly MonitorArtwork artwork;
        private Bitmap backdrop;
        private readonly Font headline = Typeface("Segoe UI", 54, FontStyle.Bold);
        private readonly Font section = Typeface("Consolas", 22, FontStyle.Bold);
        private readonly Font projectName = Typeface("Segoe UI", 31, FontStyle.Bold);
        private readonly Font hostName = Typeface("Segoe UI", 30, FontStyle.Bold);
        private readonly Font body = Typeface("Segoe UI", 23, FontStyle.Regular);
        private readonly Font modelName = Typeface("Segoe UI", 24, FontStyle.Regular);
        private readonly Font reading = Typeface("Consolas", 36, FontStyle.Bold);
        private readonly Font smallReading = Typeface("Consolas", 23, FontStyle.Bold);
        private readonly Font label = Typeface("Consolas", 17, FontStyle.Bold);

        internal MonitorScene(string atlasPath)
        {
            artwork = new MonitorArtwork(atlasPath);
        }

        private static Font Typeface(string name, float size, FontStyle style)
        {
            return new Font(name, size, style, GraphicsUnit.Pixel);
        }

        private static void Text(Graphics g, string value, Font font, Color color, RectangleF box,
            StringAlignment align = StringAlignment.Near)
        {
            using (var format = new StringFormat(StringFormatFlags.NoWrap))
            using (var brush = new SolidBrush(color))
            {
                format.Alignment = align;
                format.LineAlignment = StringAlignment.Center;
                format.Trimming = StringTrimming.EllipsisCharacter;
                g.DrawString(value, font, brush, box, format);
            }
        }

        private static string Present(string value)
        {
            return String.IsNullOrWhiteSpace(value) ? "—" : value;
        }

        private static void Line(Graphics g, Color color, float width, float x1, float y1, float x2, float y2)
        {
            using (var pen = new Pen(color, width))
                g.DrawLine(pen, x1, y1, x2, y2);
        }

        private static void Dot(Graphics g, Color color, float x, float y, float radius)
        {
            using (var brush = new SolidBrush(color))
                g.FillEllipse(brush, x - radius, y - radius, radius * 2, radius * 2);
        }

        private static void Fade(Graphics g, Rectangle area, bool horizontal, bool reverse)
        {
            Color clear = Color.FromArgb(0, Ink);
            using (var brush = new LinearGradientBrush(area, reverse ? clear : Ink, reverse ? Ink : clear,
                horizontal ? LinearGradientMode.Horizontal : LinearGradientMode.Vertical))
                g.FillRectangle(brush, area);
        }

        private void DrawBackdrop(Graphics target)
        {
            if (backdrop == null)
            {
                backdrop = new Bitmap(Width, Height);
                using (var g = Graphics.FromImage(backdrop))
                {
                    g.Clear(Ink);
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    var plate = new Rectangle(454, 103, 960, 960);
                    if (artwork.DrawPlate(g, plate))
                    {
                        Fade(g, new Rectangle(454, 103, 211, 960), true, false);
                        Fade(g, new Rectangle(1203, 103, 211, 960), true, true);
                        Fade(g, new Rectangle(454, 103, 960, 164), false, false);
                        Fade(g, new Rectangle(454, 884, 960, 179), false, true);
                    }
                    else
                    {
                        // Keep Violet framed even when the optional Blender plate is unavailable.
                        using (var surround = new SolidBrush(Panel))
                            g.FillEllipse(surround, 675, 296, 518, 518);
                        using (var ring = new Pen(Edge, 2))
                        {
                            g.DrawEllipse(ring, 675, 296, 518, 518);
                            g.DrawEllipse(ring, 687, 308, 494, 494);
                        }
                    }
                    Line(g, Edge, 1, 70, 176, 1850, 176);
                    Line(g, Magenta, 3, 70, 176, 143, 176);
                    Line(g, Color.FromArgb(66, 52, 77), 1, 70, 984, 1850, 984);
                }
            }
            target.DrawImage(backdrop, new Rectangle(0, 0, Width, Height));
        }

        internal void Draw(Graphics g, Rectangle bounds, MonitorData data, double seconds)
        {
            if (bounds.Width <= 0 || bounds.Height <= 0) return;
            var saved = g.Save();
            try
            {
                using (var brush = new SolidBrush(Color.Black))
                    g.FillRectangle(brush, bounds);
                float scale = Math.Min((float)bounds.Width / Width, (float)bounds.Height / Height);
                g.TranslateTransform(bounds.X + (bounds.Width - Width * scale) / 2,
                    bounds.Y + (bounds.Height - Height * scale) / 2);
                g.ScaleTransform(scale, scale);
                g.SetClip(new Rectangle(0, 0, Width, Height), CombineMode.Intersect);
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                DrawBackdrop(g);
                DrawHeader(g, data.FeedStatus);
                int count = data.Projects == null ? 0 : data.Projects.Count;
                int pages = Math.Max(1, (count + ProjectPageSize - 1) / ProjectPageSize);
                int page = (int)(Math.Floor(Math.Max(0, seconds) / 9) % pages);
                int first = page * ProjectPageSize;
                int visible = Math.Min(ProjectPageSize, count - first);
                bool fresh = data.FeedStatus == "Live" || data.FeedStatus == "Demo" || data.FeedStatus == "Partial";

                for (int i = 0; i < visible; i++)
                {
                    float y = 320 + i * 126;
                    var project = data.Projects[first + i];
                    var path = new[] { new PointF(536, y), new PointF(562 + i * 10, y),
                        new PointF(666 + i * 10, 500 + i * 18), new PointF(752, 500 + i * 18), new PointF(892, 555) };
                    DrawTrace(g, path, Cyan, fresh && project.Status == "working", seconds + i * 0.41);
                }
                for (int i = 0; i < 2; i++)
                {
                    float y = i == 0 ? 392 : 721;
                    float middle = i == 0 ? 498 : 640;
                    var path = new[] { new PointF(1324, y), new PointF(1276, y),
                        new PointF(1194, middle), new PointF(1138, middle), new PointF(973, 559) };
                    var host = i == 0 ? data.Local : data.Remote;
                    DrawTrace(g, path, Amber, fresh && host != null && host.RunningNodeRequest, seconds);
                }
                DrawProjects(g, data, first, visible, page, pages, fresh);
                DrawHost(g, data.Local, "THIS-MACHINE", 264);
                DrawHost(g, data.Remote, "MSI", 593);
                Text(g, "HOST TELEMETRY", section, Muted, new RectangleF(1320, 202, 510, 40));
                Text(g, data.WorkingChats, headline, White, new RectangleF(690, 196, 488, 68), StringAlignment.Center);
                Text(g, "OBSERVED WORKING CHATS", label, Muted, new RectangleF(690, 257, 488, 35), StringAlignment.Center);

                string pose = fresh ? data.VioletState : "unknown";
                artwork.DrawPortrait(g, new Rectangle(749, 344, 370, 401), pose, seconds);
                DrawActivity(g, data, fresh);
                Text(g, "The monitor feed omits GPU load, VRAM and MSI temperatures.", label, Subtle,
                    new RectangleF(68, 989, 1740, 51));
            }
            finally { g.Restore(saved); }
        }

        private void DrawHeader(Graphics g, string status)
        {
            Text(g, "VIOLET WEB", section, Magenta, new RectangleF(68, 44, 480, 32));
            Text(g, "THIS-MACHINE RUNS VIOLET", headline, White, new RectangleF(64, 75, 1280, 83));
            string caption;
            Color tone;
            switch (status)
            {
                case "Live": caption = "Live"; tone = Green; break;
                case "Partial": caption = "Partial coverage"; tone = Amber; break;
                case "Demo": caption = "Demo data"; tone = Magenta; break;
                case "Stale": caption = "Stale data"; tone = Amber; break;
                default: caption = "Feed offline"; tone = Subtle; break;
            }
            float size = Math.Min(300, g.MeasureString(caption, body).Width);
            Dot(g, tone, 1827 - size, 115, 6);
            Text(g, caption, body, tone, new RectangleF(1525, 88, 324, 55), StringAlignment.Far);
        }

        private static void DrawTrace(Graphics g, PointF[] path, Color color, bool moving, double seconds)
        {
            using (var pen = new Pen(Color.FromArgb(moving ? 155 : 77, color), moving ? 2.5f : 1.6f))
            {
                pen.LineJoin = LineJoin.Round;
                g.DrawLines(pen, path);
            }
            if (!moving) return;
            float total = 0;
            for (int i = 1; i < path.Length; i++) total += Distance(path[i - 1], path[i]);
            float position = (float)((seconds * 100) % total);
            for (int i = 1; i < path.Length; i++)
            {
                PointF a = path[i - 1], b = path[i];
                float length = Distance(a, b);
                if (position < length)
                {
                    Dot(g, color, a.X + (b.X - a.X) * position / length,
                        a.Y + (b.Y - a.Y) * position / length, 3.2f);
                    break;
                }
                position -= length;
            }
        }

        private static float Distance(PointF a, PointF b)
        {
            float dx = a.X - b.X, dy = a.Y - b.Y;
            return (float)Math.Sqrt(dx * dx + dy * dy);
        }

        private static void Card(Graphics g, Rectangle rect, Color accent)
        {
            int x = rect.Left, y = rect.Top, right = rect.Right, bottom = rect.Bottom;
            var points = new[] { new Point(x, y + 13), new Point(x + 13, y), new Point(right, y),
                new Point(right, bottom - 13), new Point(right - 13, bottom), new Point(x, bottom) };
            using (var fill = new LinearGradientBrush(rect, Color.FromArgb(46, 34, 58), Panel, 25f))
            using (var outline = new Pen(Edge, 1.7f))
            {
                g.FillPolygon(fill, points);
                g.DrawPolygon(outline, points);
            }
            Line(g, accent, 2.2f, x + 15, y, x + 66, y);
        }

        private static Color StateColor(string status)
        {
            switch (status)
            {
                case "working": return Magenta;
                case "waiting": return Amber;
                case "failed":
                case "interrupted": return Red;
                case "passed":
                case "finished": return Green;
                default: return Muted;
            }
        }

        private static string StatusText(string status)
        {
            switch (status)
            {
                case "working": return "Working";
                case "waiting": return "Needs input";
                case "failed": return "Check failed";
                case "interrupted": return "Interrupted";
                case "finished": return "Finished";
                case "passed": return "Check passed";
                case "idle": return "Idle";
                default: return "Unknown";
            }
        }

        private void DrawProjects(Graphics g, MonitorData data, int first, int count, int page, int pages, bool fresh)
        {
            Text(g, "PROJECT ACTIVITY", section, Muted, new RectangleF(67, 202, 330, 40));
            if (pages > 1)
                Text(g, (page + 1) + " / " + pages, label, Cyan, new RectangleF(400, 202, 135, 40), StringAlignment.Far);
            if (count == 0)
            {
                Card(g, new Rectangle(70, 264, 466, 113), Edge);
                string message = data.FeedStatus == "Stale" ? "Project observations expired"
                    : data.FeedStatus == "Offline" ? "Waiting for MASTER" : "No projects reported";
                Text(g, message, body, Muted, new RectangleF(91, 275, 425, 88));
            }
            for (int i = 0; i < count; i++)
            {
                var project = data.Projects[first + i];
                int y = 264 + i * 126;
                string status = fresh ? project.Status : "unknown";
                Color tone = StateColor(status);
                Card(g, new Rectangle(70, y, 466, 113), status == "unknown" || status == "idle" ? Edge : tone);
                Text(g, Present(project.Label), projectName, White, new RectangleF(90, y + 11, 424, 44));
                Dot(g, tone, 101, y + 78, 4);
                Text(g, StatusText(status), body, tone, new RectangleF(112, y + 56, 245, 44));
                Text(g, "SUBS  " + (fresh ? Present(project.Subagents) : "—"), label, Muted,
                    new RectangleF(350, y + 56, 162, 44), StringAlignment.Far);
                Dot(g, Cyan, 536, y + 56, 3.4f);
            }
        }

        private void DrawHost(Graphics g, MonitorHost host, string defaultLabel, int y)
        {
            const int x = 1324;
            Card(g, new Rectangle(x, y, 526, 305), Amber);
            Text(g, host == null || String.IsNullOrWhiteSpace(host.Label) ? defaultLabel : host.Label,
                hostName, White, new RectangleF(x + 20, y + 12, 480, 41));
            Text(g, Present(host == null ? null : host.Model), modelName, White,
                new RectangleF(x + 20, y + 57, 480, 37));
            Text(g, Present(host == null ? null : host.Request), body, Muted,
                new RectangleF(x + 20, y + 93, 480, 35));
            Line(g, Edge, 1, x + 24, y + 138, x + 502, y + 138);
            Line(g, Edge, 1, x + 250, y + 155, x + 250, y + 282);
            Metric(g, "CPU", host == null ? null : host.Cpu, x + 21, y + 148, true);
            Metric(g, "GPU", host == null ? null : host.Gpu, x + 268, y + 148, true);
            Metric(g, "GPU LOAD", host == null ? null : host.GpuLoad, x + 21, y + 235, false);
            Metric(g, "VRAM", host == null ? null : host.Vram, x + 268, y + 235, false);
        }

        private void Metric(Graphics g, string name, string value, int x, int y, bool large)
        {
            Text(g, name, label, Muted, new RectangleF(x, y, 222, 25));
            string text = Present(value);
            Text(g, text, large ? reading : smallReading, text == "—" ? Subtle : White,
                new RectangleF(x - 1, y + 21, 228, large ? 54 : 36));
        }

        private void DrawActivity(Graphics g, MonitorData data, bool fresh)
        {
            string text = fresh ? Present(data.ActivityLabel) : data.FeedStatus == "Stale" ? "Activity expired" : "Waiting for MASTER";
            Color tone = fresh ? StateColor(data.VioletState) : Muted;
            float width = Math.Max(134, Math.Min(610, g.MeasureString(text, body).Width + 49));
            var rect = new Rectangle((int)(934 - width / 2), 816, (int)width, 53);
            Card(g, rect, tone);
            Text(g, text, body, White, new RectangleF(rect.X + 10, rect.Y, rect.Width - 20, rect.Height), StringAlignment.Center);
        }

        public void Dispose()
        {
            artwork.Dispose();
            if (backdrop != null) backdrop.Dispose();
            foreach (Font font in new[] { headline, section, projectName, hostName, body, modelName, reading, smallReading, label })
                font.Dispose();
        }
    }
}
