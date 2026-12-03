using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace VioletMonitor
{
    internal sealed class MonitorArtwork : IDisposable
    {
        private const int CellWidth = 192, CellHeight = 208, Columns = 6;
        private const string PlateHash = "5f9cb0c1adfb8e840ca83ff01ba0e406d5dfe340aba366f6015a679de72887a7";
        private readonly Dictionary<string, Bitmap> sheets = new Dictionary<string, Bitmap>();
        private Bitmap plate, atlas;

        internal MonitorArtwork(string atlasPath)
        {
            // The six decoded sheets total 294 authored frames, about 45 MiB.
            // Load them once so state transitions do not block a paint with decompression.
            LoadClip("legacy_failure", 48, "7a0f2bd10d33ce40255be68e310ecfc5caa36cc5c1b39c04c6ea9e3579b80b16");
            LoadClip("legacy_waiting", 36, "8e5fd960d33ed424593b28fa250a09254f94a2289d680ff7b39781a0fadb7429");
            LoadClip("legacy_working", 36, "32fda96226beefd5ce4ca3690aa83ad745411e8918e0ca779be09e194ec43f35");
            LoadClip("new_resting", 78, "eee9417fe571e22e631ca491771c7965d7bb94970bf5003caeb580efe3e35637");
            LoadClip("legacy_neutral", 36, "f126ac1c7ee19f2d81778f2aa8f378ffbcd28ccf5b4bbdaa19b8bc9f6975e8ed");
            LoadClip("new_concerned", 60, "e88a95953a7136a70bd69447fef9706e12ebb0b73374d3eb603258b0b9bfa58c");
            using (Stream stream = typeof(MonitorArtwork).Assembly.GetManifestResourceStream("Violet.AperturePlate.png"))
                if (Matches(stream, PlateHash)) plate = LoadBitmap(stream, 480, 480);

            if (sheets.Count < 6 && !String.IsNullOrEmpty(atlasPath))
            {
                try
                {
                    using (Stream stream = File.OpenRead(atlasPath)) atlas = LoadBitmap(stream, 1536, 2288);
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }

        private static bool Matches(Stream stream, string expected)
        {
            if (stream == null || !stream.CanSeek || stream.Length < 8 || stream.Length > 8 * 1024 * 1024)
                return false;
            using (SHA256 sha = SHA256.Create())
            {
                string actual = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
                stream.Position = 0;
                return String.Equals(actual, expected, StringComparison.OrdinalIgnoreCase);
            }
        }

        private static Bitmap LoadBitmap(Stream stream, int width, int height)
        {
            try
            {
                using (var image = new Bitmap(stream))
                {
                    if (image.Width != width || image.Height != height) return null;
                    return image.Clone(new Rectangle(0, 0, width, height), PixelFormat.Format32bppPArgb);
                }
            }
            catch (ArgumentException) { return null; }
            catch (ExternalException) { return null; }
            // GDI+ also uses OutOfMemoryException for an unrecognized image format.
            catch (OutOfMemoryException) { return null; }
        }

        private void LoadClip(string name, int count, string hash)
        {
            string resource = "Interlinked.VioletBlender.v2." + name + ".bgra.deflate";
            using (Stream input = typeof(MonitorArtwork).Assembly.GetManifestResourceStream(resource))
            {
                if (Matches(input, hash)) sheets.Add(name, DecodeSheet(input, count));
            }
        }

        private static Bitmap DecodeSheet(Stream input, int count)
        {
            var sheet = new Bitmap(Columns * CellWidth, ((count + Columns - 1) / Columns) * CellHeight, PixelFormat.Format32bppPArgb);
            try
            {
                using (var packed = new DeflateStream(input, CompressionMode.Decompress, true))
                using (var cell = new Bitmap(CellWidth, CellHeight, PixelFormat.Format32bppArgb))
                using (Graphics graphics = Graphics.FromImage(sheet))
                {
                    graphics.CompositingMode = CompositingMode.SourceCopy;
                    byte[] delta = new byte[CellWidth * CellHeight * 4], pixels = new byte[delta.Length];
                    var rect = new Rectangle(0, 0, CellWidth, CellHeight);
                    for (int frame = 0; frame < count; frame++)
                    {
                        int filled = 0;
                        while (filled < delta.Length)
                        {
                            int read = packed.Read(delta, filled, delta.Length - filled);
                            if (read == 0) throw new InvalidDataException("Truncated Violet animation.");
                            filled += read;
                        }
                        // The Blender export stores each BGRA channel's change modulo 256.
                        for (int i = 0; i < pixels.Length; i++) pixels[i] = unchecked((byte)(pixels[i] + delta[i]));
                        BitmapData locked = cell.LockBits(rect, ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
                        try
                        {
                            if (locked.Stride == CellWidth * 4) Marshal.Copy(pixels, 0, locked.Scan0, pixels.Length);
                            else for (int y = 0; y < CellHeight; y++)
                                Marshal.Copy(pixels, y * CellWidth * 4, IntPtr.Add(locked.Scan0, y * locked.Stride), CellWidth * 4);
                        }
                        finally { cell.UnlockBits(locked); }
                        graphics.DrawImageUnscaled(cell, frame % Columns * CellWidth, frame / Columns * CellHeight);
                    }
                    if (packed.ReadByte() != -1) throw new InvalidDataException("Trailing Violet animation data.");
                }
                return sheet;
            }
            catch { sheet.Dispose(); throw; }
        }

        internal bool DrawPlate(Graphics g, Rectangle target)
        {
            if (plate == null || target.Width <= 0 || target.Height <= 0) return false;
            g.DrawImage(plate, target, 0, 0, plate.Width, plate.Height, GraphicsUnit.Pixel);
            return true;
        }

        internal void DrawPortrait(Graphics g, Rectangle target, string state, double seconds)
        {
            if (target.Width <= 0 || target.Height <= 0) return;
            double scale = Math.Min((double)target.Width / CellWidth, (double)target.Height / CellHeight);
            int width = Math.Max(1, (int)Math.Round(CellWidth * scale));
            int height = Math.Max(1, (int)Math.Round(CellHeight * scale));
            var bounds = new Rectangle(target.X + (target.Width - width) / 2, target.Y + (target.Height - height) / 2, width, height);
            string name;
            int atlasRow;
            switch ((state ?? "").ToLowerInvariant())
            {
                case "failure": case "failed": case "test_failed": name = "legacy_failure"; atlasRow = 5; break;
                case "waiting": name = "legacy_waiting"; atlasRow = 6; break;
                case "working": name = "legacy_working"; atlasRow = 7; break;
                case "interrupted": name = "new_concerned"; atlasRow = 0; break;
                case "resting": case "idle": name = "new_resting"; atlasRow = 0; break;
                default: name = "legacy_neutral"; atlasRow = 0; break;
            }
            if (Double.IsInfinity(seconds) || Double.IsNaN(seconds) || seconds < 0) seconds = 0;
            Rectangle cell;
            Bitmap image;
            if (sheets.TryGetValue(name, out image))
            {
                int count = image.Height / CellHeight * Columns;
                int frame = (int)Math.Floor(seconds % (count / 30.0) * 30.0 + 0.000001) % count;
                cell = new Rectangle(frame % Columns * CellWidth, frame / Columns * CellHeight, CellWidth, CellHeight);
            }
            else if (atlas != null)
            {
                image = atlas;
                int count = atlasRow == 5 ? 8 : 6;
                int column = (int)(seconds % (count / 5.0) * 5.0 + 0.000001) % count;
                cell = new Rectangle(column * CellWidth, atlasRow * CellHeight, CellWidth, CellHeight);
            }
            else
            {
                using (var format = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                using (var brush = new SolidBrush(Color.FromArgb(201, 175, 217)))
                using (var font = new Font(FontFamily.GenericSansSerif, Math.Max(8, width / 16.0f), GraphicsUnit.Pixel))
                    g.DrawString("Violet artwork unavailable", font, brush, bounds, format);
                return;
            }
            GraphicsState saved = g.Save();
            try
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.Half;
                g.DrawImage(image, bounds, cell, GraphicsUnit.Pixel);
            }
            finally { g.Restore(saved); }
        }

        public void Dispose()
        {
            foreach (Bitmap sheet in sheets.Values) sheet.Dispose();
            sheets.Clear();
            if (plate != null) { plate.Dispose(); plate = null; }
            if (atlas != null) { atlas.Dispose(); atlas = null; }
        }
    }
}
