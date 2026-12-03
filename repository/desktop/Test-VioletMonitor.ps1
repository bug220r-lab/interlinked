[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop') { throw 'Use Windows PowerShell 5.1 for this .NET Framework fixture.' }
if ([Threading.Thread]::CurrentThread.ApartmentState -ne 'STA') { throw 'Run PowerShell with -STA.' }
$exe = (Resolve-Path -LiteralPath $Executable).Path
$folder = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $folder) { throw 'Choose a fresh output folder.' }
[void][IO.Directory]::CreateDirectory($folder)

# Use the compiled desktop's real frame consumer and paint path. The fixture supplies
# HTTP responses in-process so it can reproduce a delayed frame without starting MASTER.
$fixture = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

public sealed class VioletMirrorFixture
{
    const BindingFlags Members = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
    readonly List<string> checks = new List<string>();
    readonly Color[] colors = { Color.Crimson, Color.LimeGreen, Color.RoyalBlue, Color.Gold, Color.White };
    readonly string output;
    readonly Type window;
    Form form;
    Control surface;
    Func<string, CancellationToken, Task<HttpResponseMessage>> handler;
    string lastRequestTag;
    int requestCount;

    VioletMirrorFixture(string executable, string directory)
    {
        output = directory;
        window = Assembly.LoadFrom(executable).GetType("VioletMonitor.MonitorWindow", true);
    }

    public static string[] Run(string executable, string directory)
    {
        var test = new VioletMirrorFixture(executable, directory);
        try { test.Run(); return test.checks.ToArray(); }
        finally { if(test.form != null) test.form.Dispose(); }
    }

    void Check(bool pass, string label)
    {
        if(!pass) throw new InvalidOperationException(label + " failed");
        checks.Add(label);
    }

    object Property(string name) { return window.GetProperty(name, Members).GetValue(form, null); }
    object Call(string name, params object[] args) { return window.GetMethod(name, Members).Invoke(form, args); }
    void Key(Keys key) { Call("ProcessCmdKey", new Message(), key); }

    static void Pump(Task pending)
    {
        var timer = Stopwatch.StartNew();
        while(!pending.IsCompleted && timer.ElapsedMilliseconds < 5000)
        {
            Application.DoEvents();
            Thread.Sleep(2);
        }
        if(!pending.IsCompleted) throw new TimeoutException("Test frame request did not finish");
        pending.GetAwaiter().GetResult();
    }

    void Poll() { Pump((Task)Call("PollFrameAsync")); }
    string Status { get { return (string)Property("FrameStatus"); } }
    string Tag { get { return (string)Property("FrameTag"); } }
    DateTimeOffset? Observed { get { return (DateTimeOffset?)Property("FrameObservedAt"); } }

    Task<HttpResponseMessage> Receive(string tag, CancellationToken cancel)
    {
        ++requestCount;
        lastRequestTag = tag;
        return handler(tag, cancel);
    }

    void Respond(HttpStatusCode status, byte[] jpeg = null, string tag = null, DateTimeOffset? observed = null)
    {
        handler = delegate
        {
            var response = new HttpResponseMessage(status);
            if(jpeg != null)
            {
                response.Content = new ByteArrayContent(jpeg);
                response.Content.Headers.ContentType = new MediaTypeHeaderValue("image/jpeg");
            }
            if(tag != null) response.Headers.ETag = new EntityTagHeaderValue(tag);
            if(observed.HasValue) response.Headers.TryAddWithoutValidation("X-INTERLINKED-Frame-Observed-At", observed.Value.ToString("o"));
            return Task.FromResult(response);
        };
    }

    byte[] MakeJpeg(int width, int height)
    {
        using(var src = new Bitmap(width, height))
        using(var graphics = Graphics.FromImage(src))
        using(var stream = new MemoryStream())
        {
            graphics.Clear(Color.FromArgb(42, 26, 64));
            int w = width / 4, h = height / 4;
            var patches = new[] { new Rectangle(0,0,w,h), new Rectangle(width-w,0,w,h),
                new Rectangle(0,height-h,w,h), new Rectangle(width-w,height-h,w,h),
                new Rectangle(width/2-w/2,height/2-h/2,w,h) };
            for(int i=0;i<patches.Length;++i) using(var brush = new SolidBrush(colors[i]))
                graphics.FillRectangle(brush, patches[i]);
            src.Save(stream, ImageFormat.Jpeg);
            return stream.ToArray();
        }
    }

    static bool Near(Color a, Color b)
    {
        return Math.Abs(a.R-b.R) <= 15 && Math.Abs(a.G-b.G) <= 15 && Math.Abs(a.B-b.B) <= 15;
    }

    void Click(string textPrefix)
    {
        var view = (ToolStripMenuItem)form.MainMenuStrip.Items[0];
        var item = view.DropDownItems.OfType<ToolStripMenuItem>().Single(x =>
            x.Text.TrimStart('&').StartsWith(textPrefix, StringComparison.OrdinalIgnoreCase));
        item.PerformClick();
    }

    Bitmap Paint(int width, int height)
    {
        surface.Dock = DockStyle.None;
        surface.Size = new Size(width, height);
        var target = new Bitmap(width, height);
        try
        {
            using(var g = Graphics.FromImage(target))
            using(var args = new PaintEventArgs(g, new Rectangle(0,0,width,height)))
                Call("PaintMonitor", surface, args);
            return target;
        }
        catch { target.Dispose(); throw; }
    }

    void CheckMarkers(Bitmap frame, Rectangle image, string label)
    {
        var sites = new[] {new Point(4,4), new Point(96,4), new Point(4,96), new Point(96,96), new Point(50,50)};
        for(int i=0;i<sites.Length;++i)
        {
            var pixel = frame.GetPixel(image.X + image.Width*sites[i].X/100, image.Y + image.Height*sites[i].Y/100);
            Check(Near(pixel, colors[i]), label+" marker "+(i+1));
        }
    }

    [DllImport("user32.dll", EntryPoint="GetWindowLongW")] static extern int GetWindowLong(IntPtr handle, int index);
    [DllImport("user32.dll", EntryPoint="SetWindowLongW")] static extern int SetWindowLong(IntPtr handle, int index, int value);

    void Run()
    {
        byte[] jpeg = MakeJpeg(480,480);
        File.WriteAllBytes(Path.Combine(output, "source-480.jpg"), jpeg);
        Respond(HttpStatusCode.ServiceUnavailable);
        Func<string,CancellationToken,Task<HttpResponseMessage>> get = Receive;
        form = (Form)Activator.CreateInstance(window, Members, null, new object[] {get}, null);
        surface = form.Controls.Find("monitorSurface", true).Single();
        // Visibility drives the real polling gate. Opacity and WS_EX_NOACTIVATE let this
        // fixture exercise that code without showing imagery or taking keyboard focus.
        form.ShowInTaskbar = false;
        form.Opacity = 0;
        SetWindowLong(form.Handle,-20,GetWindowLong(form.Handle,-20) | 0x08000000);
        form.Show();
        foreach(var f in window.GetFields(Members))
            if(typeof(System.Windows.Forms.Timer).IsAssignableFrom(f.FieldType))
                ((System.Windows.Forms.Timer)f.GetValue(form)).Stop();

        var stamp = DateTimeOffset.UtcNow;
        Respond(HttpStatusCode.OK, jpeg, "\"23\"", stamp);
        Poll();
        Check(Status == "Live" && Tag == "\"23\"" && Observed == stamp, "200 accepts the sequenced JPEG and original timestamp");
        Respond(HttpStatusCode.NotModified, null, "\"23\"", stamp);
        Poll();
        Check(Status == "Live" && lastRequestTag == "\"23\"" && Observed == stamp, "304 uses last ETag and keeps the frame");

        Click("Stretch to 16:9");
        Check(!(bool)Property("PreserveAspect"), "View selects 16:9 stretch");
        foreach(int h in new[] {1080,1440})
        {
            int w = h*16/9;
            Click(w.ToString());
            Check((int)Property("RenderHeight") == h, "View selects "+w+"x"+h);
            using(var pixels = Paint(w,h))
            {
                var size = new Size(w,h);
                Check((Size)Property("OutputSize") == size && (Size)Property("RasterSize") == size,
                    "Selected native backing bitmap is "+w+"x"+h);
                CheckMarkers(pixels,new Rectangle(0,0,w,h),w+"x"+h+" stretched");
                pixels.Save(Path.Combine(output,"Violet-"+w+"x"+h+".png"), ImageFormat.Png);
            }
        }
        Click("Fit original proportions");
        Check((bool)Property("PreserveAspect"), "View selects original proportions");
        using(var pixels = Paint(1920,1080))
        {
            var square = new Rectangle(420,0,1080,1080);
            CheckMarkers(pixels,square,"Proportional fit");
            Check(!Near(pixels.GetPixel(60,60),colors[0]) && !Near(pixels.GetPixel(1860,60),colors[1]), "Proportional view keeps the square centered with side margins");
            pixels.Save(Path.Combine(output,"Violet-proportional-fit.png"),ImageFormat.Png);
        }

        Key(Keys.D1); Check((int)Property("RenderHeight")==1080, "1 selects Full HD");
        Key(Keys.D2); Check((int)Property("RenderHeight")==1440, "2 selects QHD");
        var before = form.Bounds;
        var display = Screen.FromControl(form).Bounds;
        Key(Keys.F11);
        Check((bool)Property("FullScreen") && form.FormBorderStyle == FormBorderStyle.None && form.Bounds == display, "F11 covers the selected monitor");
        Click("Stretch to 16:9");
        foreach(int h in new[] {1080,1440})
        {
            Key(h==1080 ? Keys.D1 : Keys.D2);
            using(var small = Paint(960,540))
            {
                Check((Size)Property("RasterSize") == new Size(h*16/9,h) && form.Bounds == display,
                    "Fullscreen retains selected native raster at "+h+"p independently of the screen");
                CheckMarkers(small,new Rectangle(0,0,960,540),h+"p fullscreen raster fitted to smaller client");
            }
        }
        Key(Keys.Escape);
        Check(!(bool)Property("FullScreen") && form.Bounds == before, "Escape restores original window bounds");

        Respond(HttpStatusCode.ServiceUnavailable); Poll();
        Check(Status == "Waiting" && String.IsNullOrEmpty(Tag), "503 clears the cached live frame");
        using(var empty = Paint(960,540))
            Check(!Near(empty.GetPixel(40,24),colors[0]), "503 removes previous pixels from presentation");
        var old = DateTimeOffset.UtcNow.AddSeconds(-20);
        Respond(HttpStatusCode.OK, jpeg, "\"24\"", old); Poll();
        Check(Status == "Stale" && String.IsNullOrEmpty(Tag), "An expired 200 never presents an old picture as live");
        stamp = DateTimeOffset.UtcNow;
        Respond(HttpStatusCode.OK, jpeg, "\"25\"", stamp); Poll();
        Check(Status == "Live" && String.IsNullOrEmpty(lastRequestTag), "A new JPEG restores display after stale/unavailable results");
        Respond(HttpStatusCode.NotModified, null, "\"25\"", stamp.AddMilliseconds(-1)); Poll();
        Check(Status == "Unavailable" && !Observed.HasValue, "A 304 with a changed timestamp cannot renew a frame");
        stamp = DateTimeOffset.UtcNow.AddSeconds(-4);
        Respond(HttpStatusCode.OK, jpeg, "\"26\"", stamp); Poll();
        Check(Status == "Live", "Age test starts with a live frame");
        Thread.Sleep(1100);
        Respond(HttpStatusCode.NotModified, null, "\"26\"", stamp); Poll();
        Check(Status == "Stale" && !(bool)Property("HasLiveFrame"), "An unchanged frame expires even while receiving 304");
        Respond(HttpStatusCode.OK, new byte[] {0,1,2,3}, "\"26\"", DateTimeOffset.UtcNow); Poll();
        Check(Status != "Live" && String.IsNullOrEmpty(Tag), "Malformed JPEG clears live status");
        Respond(HttpStatusCode.OK, MakeJpeg(320,240), "\"27\"", DateTimeOffset.UtcNow); Poll();
        Check(Status != "Live" && String.IsNullOrEmpty(Tag), "Wrong-sized JPEG is refused");
        Respond(HttpStatusCode.OK, jpeg, "\"28\"", DateTimeOffset.UtcNow); Poll();
        Check(Status == "Live" && Tag == "\"28\"", "Valid frame recovers after bad images");

        var delayed = new TaskCompletionSource<HttpResponseMessage>();
        CancellationToken token = CancellationToken.None;
        handler = delegate(string tag, CancellationToken cancel) {
            token = cancel;
            cancel.Register(delegate { delayed.TrySetCanceled(); });
            return delayed.Task;
        };
        int beforeRequests = requestCount;
        var outstanding = (Task)Call("PollFrameAsync");
        var overlapping = (Task)Call("PollFrameAsync");
        Check(requestCount == beforeRequests+1 && !outstanding.IsCompleted, "At most one frame request is outstanding");
        form.Close();
        try { Pump(Task.WhenAll(outstanding,overlapping)); } catch(OperationCanceledException) {}
        Check(token.IsCancellationRequested, "Closing the mirror cancels its outstanding request");
    }
}
'@
Add-Type -TypeDefinition $fixture -ReferencedAssemblies System.Drawing,System.Windows.Forms,System.Net.Http,System.Core
$checks = [VioletMirrorFixture]::Run($exe, $folder)
[pscustomobject]@{checks=$checks.Count;passed=$checks;frames=$folder}
