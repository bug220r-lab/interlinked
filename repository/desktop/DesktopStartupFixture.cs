using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// The Python runner compiles the five production startup, close and pipe-reading
// methods into this partial class. UI and API calls are recorded in memory.
partial class MainWindow
{
    class Options
    {
        public string Python, App, DemoState, MasterWorker, MasterViolet;
        public bool Demo = true, Smoke, Background;
    }
    class Label { public string Text; }
    class CoreWebView2Environment { public static void GetAvailableBrowserVersionString() {} }
    class WebView2RuntimeNotFoundException : Exception {}
    class MessageBox { public static void Show(object owner, string text, string title) {} }
    class MasterTray
    {
        public readonly bool BackgroundEnabled;
        public MasterTray(MainWindow owner, bool demo, bool background, object api, Action activate, Func<Task<bool>> quit, Action openMirror = null)
        {
            BackgroundEnabled = background;
        }
        public void Start() {}
    }

    readonly Options options = new Options();
    readonly Label status = new Label();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Dictionary<string, object> checks = new Dictionary<string, object>();
    readonly List<Form> audits = new List<Form>();
    Process service;
    MasterTray masterTray;
    bool ready, allowClose, serviceEnded, askingQuit, closeRequestedDuringStartup;
    bool IsDisposed, Disposing, IsHandleCreated = true;
    string startupError, token, origin, profilePath, profileKey = "fixture";
    int ExitCode, views, hides, quits;
    bool busy;
    string failure;
    object Api;
    void ActivateWindow() {}
    void OpenCoolerMirror() {}
    void CloseCoolerMirror() {}
    void StopAiVoice() {}
    void Phase(string name) {}
    void WriteReceipt() {}
    void BeginInvoke(Action action) { action(); }
    void ShowFailure(string text) { failure = text; }
    void Hide() { hides++; }
    void Close() { IsDisposed = true; }
    Task<bool> Quit(bool show) { quits++; return Task.FromResult(!busy); }
    Task CreateView(Uri uri) { views++; ready = true; return Task.FromResult(0); }
    static string Quote(string value) { return "\"" + value + "\""; }

    const string Address = "http://127.0.0.1:46001";
    static readonly string Token = new string('x', 48);

    void RequestClose()
    {
        var request = new FormClosingEventArgs(CloseReason.UserClosing, false);
        OnClosing(this, request);
        if (!request.Cancel || service.HasExited || quits != 0)
            throw new Exception("Close interrupted the child before it sent the handshake.");
    }

    static async Task Scenario(string directory, string name)
    {
        var window = new MainWindow();
        string signal = Path.Combine(directory, name);
        window.options.App = signal;
        window.options.DemoState = directory;
        window.options.Python = System.Reflection.Assembly.GetExecutingAssembly().Location;
        window.options.Background = name == "background-close";
        window.busy = name == "busy-close";
        Task startup = window.Start();
        try
        {
            if (name.EndsWith("-close") && name != "idle-close") window.RequestClose();
            if (name != "fast") await Task.Delay(30800);
            if (name == "idle-close") window.RequestClose();
            if (name == "late" && String.IsNullOrWhiteSpace(window.status.Text))
                throw new Exception("The host never reported delayed startup.");
            File.WriteAllText(signal + ".preparing", name == "eof-close" ? "eof" : "hello");
            File.Move(signal + ".preparing", signal + ".release");
            await startup;
            if (name == "eof-close")
            {
                // The child exit event can follow the EOF read.
                for (int i = 0; i < 100 && !window.IsDisposed; i++) await Task.Delay(20);
                if (!window.IsDisposed || window.views != 0 || window.quits != 0)
                    throw new Exception("The outstanding close request was lost on EOF.");
            }
            else
            {
                int expectedQuits = name == "idle-close" || name == "busy-close" ? 1 : 0;
                if (window.ExitCode != 0 || window.failure != null || window.origin != Address ||
                    window.token != Token || window.views != (name == "idle-close" ? 0 : 1) ||
                    window.quits != expectedQuits || window.hides != (name == "background-close" ? 1 : 0) ||
                    window.service.HasExited)
                    throw new Exception(String.Format("views={0} quits={1} hides={2} failure={3}",
                        window.views, window.quits, window.hides, window.failure));
            }
            Console.WriteLine("PASS " + name);
        }
        finally
        {
            File.WriteAllText(signal + ".done", "");
            if (!window.service.WaitForExit(5000)) throw new Exception("Fixture child did not exit.");
        }
    }

    static int ServeFixture(string signal)
    {
        var elapsed = Stopwatch.StartNew();
        while (!File.Exists(signal + ".release") && !File.Exists(signal + ".done"))
        {
            if (elapsed.Elapsed.TotalSeconds > 75) return 2;
            Thread.Sleep(10);
        }
        if (File.Exists(signal + ".done") || File.ReadAllText(signal + ".release") == "eof") return 0;
        Console.WriteLine("{\"format\":\"interlinked-desktop-startup-v1\",\"url\":\"" + Address + "/#" + Token + "\"}");
        Console.WriteLine("post-handshake diagnostic");
        Console.Out.Flush();
        while (!File.Exists(signal + ".done"))
        {
            if (elapsed.Elapsed.TotalSeconds > 75) return 2;
            Thread.Sleep(10);
        }
        return 0;
    }

    static int Main(string[] args)
    {
        if (args[0] == "-I") return ServeFixture(args[4]);
        var names = new[] { "fast", "late", "idle-close", "busy-close", "background-close", "eof-close" };
        var cases = names.Select(name => Scenario(args[0], name)).ToArray();
        try { Task.WhenAll(cases).GetAwaiter().GetResult(); }
        catch
        {
            for (int i = 0; i < cases.Length; i++)
                if (cases[i].IsFaulted) Console.WriteLine("FAIL " + names[i] + ": " + cases[i].Exception.GetBaseException().Message);
            return 1;
        }
        return 0;
    }
}
