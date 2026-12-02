using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;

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

    private static Bitmap Dashboard(Assembly assembly, string layout, string mode)
    {
        Type type = assembly.GetType("InterlinkedMaster.Worker", true);
        using (var worker = (IDisposable)Activator.CreateInstance(type, true)) {
            bool fallback = mode == "fallback";
            var settings = new Dictionary<string,object> {
                {"layout", layout}, {"mode", fallback ? "dashboard" : mode}, {"captureEnabled", false}
            };
            if (fallback) {
                // Simulate the production rejection path without modifying the assembly.
                object player = type.GetField("violetAnimations",NonPublicInstance).GetValue(worker);
                object library = player.GetType().GetField("clips",NonPublicInstance).GetValue(player);
                var rejected = (HashSet<string>)library.GetType().GetField("rejected",NonPublicInstance).GetValue(library);
                rejected.Add("legacy_neutral");
            }
            return (Bitmap)type.GetMethod("DrawFrame", NonPublicInstance).Invoke(worker,
                new object[] { new Dictionary<string,object>(), settings, 1.0 });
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

        Rectangle portrait = new Rectangle(171,152,138,149);
        Rectangle caption = new Rectangle(175,285,130,15);
        using (var label = new Bitmap(480,480,PixelFormat.Format24bppRgb))
        using (var graphics = Graphics.FromImage(label))
        using (var font = new Font("Segoe UI",12,FontStyle.Bold,GraphicsUnit.Pixel))
        using (var ink = new SolidBrush(Color.FromArgb(245,240,255)))
        using (var format = new StringFormat {Alignment=StringAlignment.Center, LineAlignment=StringAlignment.Center,
            Trimming=StringTrimming.EllipsisCharacter, FormatFlags=StringFormatFlags.NoWrap}) {
            graphics.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
            graphics.DrawString("Neutral",font,ink,caption,format);
            foreach (string layout in new[] {"violet_web", "violet_focus", "command_deck"})
            foreach (string mode in new[] {"dashboard", "live_mini", "fallback"})
            using (var before = Dashboard(released,layout,mode))
            using (var after = Dashboard(candidate,layout,mode)) {
                bool hasCaption = layout == "violet_web" && mode == "dashboard";
                int verifiedInk = 0;
                for (int y = 0; y < after.Height; ++y)
                for (int x = 0; x < after.Width; ++x) {
                    int pixel = after.GetPixel(x,y).ToArgb();
                    if ((!hasCaption || !portrait.Contains(x,y)) && pixel != before.GetPixel(x,y).ToArgb())
                        throw new InvalidDataException("Unexpected panel change on " + layout + "/" + mode);
                    if (hasCaption && caption.Contains(x,y) && label.GetPixel(x,y).R > 100) {
                        if (pixel != label.GetPixel(x,y).ToArgb())
                            throw new InvalidDataException("Native Web frame lacks its centered Neutral title.");
                        ++verifiedInk;
                    }
                }
                if (hasCaption && verifiedInk < 35) throw new InvalidDataException("Expected a readable glyph mask.");
            }
        }
        Console.WriteLine("PASS: 14 manifest titles, rendered Neutral title, Web bounds, Focus, Command Deck, Live Mini and fallback.");
    }

    private static int FindUnique(byte[] image, byte[] marker)
    {
        int found = -1;
        for (int i = 0; i <= image.Length - marker.Length; ++i) {
            if (image[i] != marker[0]) continue;
            int j = 1;
            while (j < marker.Length && image[i + j] == marker[j]) ++j;
            if (j != marker.Length) continue;
            if (found >= 0) throw new InvalidDataException("Ambiguous module-version identifier in PE.");
            found = i;
        }
        return found;
    }

    private static void ClearBuildMetadata(byte[] image, Guid mvid)
    {
        int header = BitConverter.ToInt32(image, 0x3C);
        if (header < 0 || header > image.Length - 24 || BitConverter.ToUInt32(image, header) != 0x4550)
            throw new InvalidDataException("Invalid PE signature.");
        Array.Clear(image, header + 8, 4); // COFF TimeDateStamp
        byte[] guidBytes = mvid.ToByteArray();
        int binary = FindUnique(image, guidBytes);
        if (binary < 0) throw new InvalidDataException("Module-version identifier missing from PE.");
        Array.Clear(image, binary, guidBytes.Length);
        // The Framework compiler also includes that same MVID in its generated type name.
        const string typePrefix = "<PrivateImplementationDetails>{";
        string text = mvid.ToString("D").ToUpperInvariant();
        int generated = FindUnique(image, Encoding.ASCII.GetBytes(typePrefix + text + "}\0"));
        if (generated >= 0) Array.Clear(image, generated + typePrefix.Length, text.Length);
    }

    private static int Main(string[] args)
    {
        try {
            if (args.Length != 3) throw new ArgumentException("Expected release EXE, rebuilt EXE and strict-image flag.");
            byte[] before = File.ReadAllBytes(args[0]), after = File.ReadAllBytes(args[1]);
            Assembly released = Assembly.Load(before), rebuilt = Assembly.Load(after);
            ClearBuildMetadata(before, released.ManifestModule.ModuleVersionId);
            ClearBuildMetadata(after, rebuilt.ManifestModule.ModuleVersionId);
            bool equivalent = SameBytes(before, after);
            Console.WriteLine("PE bytes match after excluding the COFF timestamp and module-version identifier: " + equivalent);
            if (Boolean.Parse(args[2]) && !equivalent)
                throw new InvalidDataException("Rebuilt PE differs outside compiler-generated identifiers.");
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
