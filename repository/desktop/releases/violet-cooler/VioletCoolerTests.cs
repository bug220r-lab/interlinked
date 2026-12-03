using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

// Compare the released and rebuilt renderers without starting a worker or opening a device.
internal static class VioletCoolerTests
{
    private sealed class Clip
    {
        internal readonly string Id;
        internal readonly int Frames;
        internal readonly int HoldFrames;

        internal Clip(string id, int frames, int holdFrames = 0)
        {
            Id = id;
            Frames = frames;
            HoldFrames = holdFrames;
        }
    }

    private static readonly Clip[] Clips = {
        new Clip("new_thinking", 48), new Clip("new_reviewing", 54),
        new Clip("new_success", 48, 8), new Clip("new_finished", 54, 9),
        new Clip("new_listening", 42), new Clip("new_speaking", 30),
        new Clip("new_reconnecting", 60), new Clip("new_resting", 78),
        new Clip("new_greeting", 48, 8), new Clip("new_concerned", 60),
        new Clip("legacy_neutral", 36), new Clip("legacy_failure", 48),
        new Clip("legacy_waiting", 36), new Clip("legacy_working", 36)
    };

    private sealed class Portrait : IDisposable
    {
        private readonly IDisposable player;
        private readonly MethodInfo draw;
        private readonly Bitmap image = new Bitmap(192, 208, PixelFormat.Format32bppArgb);
        private readonly Rectangle bounds = new Rectangle(0, 0, 192, 208);
        private readonly Graphics graphics;
        private readonly byte[] pixels = new byte[192 * 208 * 4];
        private readonly SHA256 hash = SHA256.Create();

        internal Portrait(Assembly assembly)
        {
            Type type = assembly.GetType("InterlinkedMaster.VioletAnimationPlayer", true);
            player = (IDisposable)Activator.CreateInstance(type, true);
            draw = type.GetMethod("DrawById", BindingFlags.Instance | BindingFlags.NonPublic);
            graphics = Graphics.FromImage(image);
        }

        internal string Fingerprint(string id, int tick)
        {
            graphics.Clear(Color.FromArgb(23, 47, 71));
            if (!(bool)draw.Invoke(player, new object[] { graphics, id, tick, bounds }))
                throw new InvalidDataException("Unrecognized clip: " + id);
            BitmapData locked = image.LockBits(bounds, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            try {
                for (int y = 0; y < bounds.Height; ++y)
                    Marshal.Copy(IntPtr.Add(locked.Scan0, y * locked.Stride), pixels, y * bounds.Width * 4, bounds.Width * 4);
            } finally {
                image.UnlockBits(locked);
            }
            return Convert.ToBase64String(hash.ComputeHash(pixels));
        }

        public void Dispose()
        {
            graphics.Dispose();
            image.Dispose();
            player.Dispose();
            hash.Dispose();
        }
    }

    private static bool SameBytes(byte[] a, byte[] b)
    {
        if (a.Length != b.Length) return false;
        for (int i = 0; i < a.Length; ++i)
            if (a[i] != b[i]) return false;
        return true;
    }

    private const BindingFlags NonPublicInstance = BindingFlags.Instance | BindingFlags.NonPublic;

    private static void RejectNeutral(Type type, object worker)
    {
        object player = type.GetField("violetAnimations",NonPublicInstance).GetValue(worker);
        object library = player.GetType().GetField("clips",NonPublicInstance).GetValue(player);
        var rejected = (HashSet<string>)library.GetType().GetField("rejected",NonPublicInstance).GetValue(library);
        rejected.Add("legacy_neutral");
    }

    private static Dictionary<string,object> Settings(string layout, string mode)
    {
        return new Dictionary<string,object> {
            {"layout", layout}, {"mode", mode == "fallback" ? "dashboard" : mode}, {"captureEnabled", false}
        };
    }

    private static Bitmap Dashboard(Assembly assembly, string layout, string mode)
    {
        Type type = assembly.GetType("InterlinkedMaster.Worker", true);
        using (var worker = (IDisposable)Activator.CreateInstance(type, true)) {
            if (mode == "fallback") RejectNeutral(type,worker);
            return (Bitmap)type.GetMethod("DrawFrame", NonPublicInstance).Invoke(worker,
                new object[] { new Dictionary<string,object>(), Settings(layout,mode), 1.0 });
        }
    }

    private static Bitmap CheckResources(Assembly released, Assembly candidate)
    {
        const string plateName = "Violet.AperturePlate.png";
        const string plateHash = "5F9CB0C1ADFB8E840CA83FF01BA0E406D5DFE340ABA366F6015A679DE72887A7";
        string[] originals = released.GetManifestResourceNames();
        if (originals.Length != 16 || candidate.GetManifestResourceNames().Length != originals.Length + 1)
            throw new InvalidDataException("Expected all sixteen original resources and the aperture plate.");
        using (var sha = SHA256.Create()) {
            foreach (string name in originals)
            using (Stream oldResource = released.GetManifestResourceStream(name))
            using (Stream newResource = candidate.GetManifestResourceStream(name)) {
                if (newResource == null || !SameBytes(sha.ComputeHash(oldResource), sha.ComputeHash(newResource)))
                    throw new InvalidDataException("Changed artwork resource: " + name);
            }
            using (Stream stream = candidate.GetManifestResourceStream(plateName)) {
                if (stream == null || BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","") != plateHash)
                    throw new InvalidDataException("Unexpected aperture plate resource.");
                stream.Position = 0;
                using (var decoded = new Bitmap(stream)) {
                    if (decoded.Size != new Size(480,480) || decoded.RawFormat.Guid != ImageFormat.Png.Guid)
                        throw new InvalidDataException("Expected a native 480 x 480 PNG.");
                    var plate = new Bitmap(480,480,PixelFormat.Format24bppRgb);
                    using (var graphics = Graphics.FromImage(plate)) graphics.DrawImage(decoded,
                        new Rectangle(0,0,480,480),new Rectangle(0,0,480,480),GraphicsUnit.Pixel);
                    return plate;
                }
            }
        }
    }

    private static void ComparePixels(Bitmap expected, Bitmap actual, Rectangle region, string label)
    {
        for (int y = region.Top; y < region.Bottom; ++y)
        for (int x = region.Left; x < region.Right; ++x) {
            if (actual.GetPixel(x,y).ToArgb() != expected.GetPixel(x,y).ToArgb())
                throw new InvalidDataException(String.Format("{0} differs at ({1},{2}): expected {3}, found {4}.",
                    label,x,y,expected.GetPixel(x,y),actual.GetPixel(x,y)));
        }
    }

    private static void CheckWebPanel(Assembly released, Bitmap plate, Bitmap after, string mode)
    {
        var portrait = new Rectangle(171,152,138,148);
        var normal = new Rectangle(177,152,126,136);
        var fallback = new Rectangle(171,152,138,149);
        var mini = new Rectangle(178,165,124,134);
        var caption = new Rectangle(175,285,130,15);
        Type type = released.GetType("InterlinkedMaster.Worker",true);
        // Draw only the trusted 1.1 portrait pass over the known plate. This checks the
        // actual Web composite, including transparent edges and absence of a fallback caption.
        using (var expected = plate.Clone(new Rectangle(0,0,480,480),PixelFormat.Format24bppRgb))
        using (var worker = (IDisposable)Activator.CreateInstance(type,true)) {
            using (var g = Graphics.FromImage(expected)) {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                // The two explicit host slots now exist even before either host reports.
                // Their static connectors are visible through the portrait's transparent edge.
                Color orange = Color.FromArgb(255,104,0);
                using (var halo = new Pen(Color.FromArgb(30,orange),7))
                using (var line = new Pen(Color.FromArgb(210,orange),1)) {
                    foreach (bool local in new[] {true,false}) {
                        PointF[] route = {new PointF(local?123:353,322), new PointF(local?123:353,318),
                            new PointF(local?172:308,318), new PointF(local?172:308,296),
                            new PointF(local?210:270,296), new PointF(240,245)};
                        g.DrawLines(halo,route);
                        g.DrawLines(line,route);
                    }
                }
                if (mode == "fallback") RejectNeutral(type,worker);
                Rectangle target = mode == "dashboard" ? normal : mode == "live_mini" ? mini : fallback;
                type.GetMethod("DrawViolet",NonPublicInstance).Invoke(worker,new object[] {
                    g,new Dictionary<string,object>(),Settings("violet_web",mode),1.0,target
                });
                if (mode == "dashboard")
                using (var font = new Font("Segoe UI",12,FontStyle.Bold,GraphicsUnit.Pixel))
                using (var ink = new SolidBrush(Color.FromArgb(245,240,255)))
                using (var face = new SolidBrush(Color.FromArgb(31,20,43)))
                using (var format = new StringFormat {Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center,
                    Trimming=StringTrimming.EllipsisCharacter,FormatFlags=StringFormatFlags.NoWrap}) {
                    int width = (int)Math.Ceiling(g.MeasureString("Neutral",font).Width)+4;
                    g.FillRectangle(face,caption.X+(caption.Width-width)/2,caption.Y,width,caption.Height);
                    g.DrawString("Neutral",font,ink,caption,format);
                }
            }
            ComparePixels(expected,after,portrait,"Web portrait and caption, " + mode);
        }
        // A clear part of the empty project field exposes shell bevels and the outer rim.
        ComparePixels(plate,after,new Rectangle(18,67,144,125),"Web aperture plate, " + mode);
        // The host panels share an opaque plum face. Check the chamfer opening and the
        // top-to-bottom tone at the right margin clear of text, numbers, and bars.
        foreach (int left in new[] {16,246}) {
            if (after.GetPixel(left+1,371) != plate.GetPixel(left+1,371))
                throw new InvalidDataException("The clipped host corner obscured the backing plate.");
            Color upper = after.GetPixel(left+209,391), lower = after.GetPixel(left+209,428);
            if (lower.B <= lower.R || lower.R <= lower.G || upper.R <= lower.R || upper.B <= lower.B)
                throw new InvalidDataException("Missing vertical plum host face.");
        }
    }

    private static void CheckCaptions(Assembly released, Assembly candidate)
    {
        Type type = candidate.GetType("InterlinkedMaster.Worker", true);
        MethodInfo title = type.GetMethod("WebAnimationTitle", BindingFlags.Static | BindingFlags.NonPublic);
        foreach (Clip clip in Clips) {
            string name = clip.Id.Substring(clip.Id.IndexOf('_') + 1);
            string expected = Char.ToUpperInvariant(name[0]) + name.Substring(1);
            if (!Equals(title.Invoke(null, new object[] {clip.Id}), expected))
                throw new InvalidDataException("Manifest title differs for " + clip.Id);
        }
        foreach (string id in new string[] {null, "", "unknown"})
            if (title.Invoke(null, new object[] {id}) != null)
                throw new InvalidDataException("Unknown artwork received a title.");

        using (var plate = CheckResources(released,candidate)) {
            foreach (string layout in new[] {"violet_web", "violet_focus", "command_deck"})
            foreach (string mode in new[] {"dashboard", "live_mini", "fallback"})
            using (var before = Dashboard(released,layout,mode))
            using (var after = Dashboard(candidate,layout,mode)) {
                if (after.Size != new Size(480,480)) throw new InvalidDataException("Unexpected panel size.");
                if (layout == "violet_web") CheckWebPanel(released,plate,after,mode);
                else {
                    Rectangle local = layout == "command_deck" ? new Rectangle(17,13,148,134) : new Rectangle(18,106,123,57);
                    Rectangle remote = layout == "command_deck" ? Rectangle.Empty : new Rectangle(340,106,123,57);
                    for (int y=0; y<480; ++y)
                    for (int x=0; x<480; ++x)
                        if (!local.Contains(x,y) && !remote.Contains(x,y) && before.GetPixel(x,y) != after.GetPixel(x,y))
                            throw new InvalidDataException(String.Format("Unexpected {0}/{1} render at ({2},{3})",layout,mode,x,y));
                }
            }
        }
        Console.WriteLine("PASS: 16 original resources, pinned native plate, all 14 titles, Web portrait/Neutral caption/host panels, Live Mini and fallback, six non-Web renders outside the model readouts.");
    }

    private static int Main(string[] args)
    {
        try {
            if (args.Length != 2) throw new ArgumentException("Expected the original 1.1.0 artwork worker and the rebuilt caption renderer.");
            Assembly released = Assembly.Load(File.ReadAllBytes(args[0])), rebuilt = Assembly.Load(File.ReadAllBytes(args[1]));
            int total = 0, distinct = 0;
            var signatures = new HashSet<string>();
            using (var original = new Portrait(released))
            using (var candidate = new Portrait(rebuilt)) {
                foreach (var clip in Clips) {
                    var sequence = new List<string>();
                    var unique = new HashSet<string>();
                    for (int tick = 0; tick < clip.Frames; ++tick) {
                        string value = candidate.Fingerprint(clip.Id, tick);
                        if (value != original.Fingerprint(clip.Id, tick))
                            throw new InvalidDataException("Pixel mismatch in " + clip.Id + " at tick " + tick);
                        sequence.Add(value);
                        unique.Add(value);
                    }
                    int last = sequence.Count - 1;
                    for (int tick = 1; tick <= last; ++tick) {
                        bool consecutiveHold = clip.HoldFrames > 0 && tick > clip.Frames - clip.HoldFrames;
                        if ((sequence[tick] == sequence[tick - 1]) != consecutiveHold)
                            throw new InvalidDataException("Unexpected hold in " + clip.Id + " at tick " + tick);
                    }
                    string boundary = clip.HoldFrames > 0 ? sequence[last] : sequence[0];
                    if (candidate.Fingerprint(clip.Id, -1) != sequence[0] ||
                        candidate.Fingerprint(clip.Id, clip.Frames) != boundary ||
                        (clip.HoldFrames == 0 && sequence[0] == sequence[last]))
                        throw new InvalidDataException("Incorrect playback boundary in " + clip.Id);
                    signatures.Add(String.Join("|", sequence.ToArray()));
                    distinct += unique.Count;
                    total += sequence.Count;
                }
            }
            if (total != 678 || distinct != 656 || signatures.Count != Clips.Length)
                throw new InvalidDataException("Unexpected clip inventory or number of unique frames.");
            Console.WriteLine("PASS: 14 distinct clips, 678 native frame comparisons, 656 unique within-clip frames, all playback boundaries.");
            CheckCaptions(released, rebuilt);
            return 0;
        } catch (Exception error) {
            Console.Error.WriteLine(error);
            return 1;
        }
    }
}
