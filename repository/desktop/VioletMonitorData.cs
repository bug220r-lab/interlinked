using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using Row = System.Collections.Generic.Dictionary<string, object>;

namespace VioletMonitor
{
    internal sealed class MonitorProject
    {
        internal string Label, Status, Subagents;
    }

    internal sealed class MonitorHost
    {
        internal string Label;
        internal string Model = MonitorData.Missing, Request = MonitorData.Missing;
        internal bool RunningNodeRequest;
        internal string Cpu = MonitorData.Missing, Gpu = MonitorData.Missing;
        // The reduced snapshot has no per-GPU load, VRAM or MSI temperature fields.
        internal string GpuLoad = MonitorData.Missing, Vram = MonitorData.Missing;
    }

    internal sealed class MonitorData
    {
        internal const string Missing = "\u2014";
        private const int MaxBytes = 256 * 1024; // The MASTER publisher's MAX_JSON.
        internal string FeedStatus = "Offline", VioletState = "unknown", ActivityLabel = "Awaiting MASTER";
        internal string WorkingChats = Missing;
        internal readonly List<MonitorProject> Projects = new List<MonitorProject>();
        internal readonly MonitorHost Local = new MonitorHost { Label = "THIS-MACHINE" };
        internal readonly MonitorHost Remote = new MonitorHost { Label = "MSI" };

        internal static MonitorData Read(string path, DateTime nowUtc)
        {
            try
            {
                // The publisher replaces the file atomically. A reader must allow that rename.
                using (var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    if (file.Length == 0 || file.Length > MaxBytes) return new MonitorData();
                    using (var reader = new BinaryReader(file))
                    {
                        var bytes = reader.ReadBytes((int)file.Length);
                        return FromJson(new UTF8Encoding(false, true).GetString(bytes).TrimStart('\uFEFF'), nowUtc);
                    }
                }
            }
            catch (IOException) { return new MonitorData(); }
            catch (UnauthorizedAccessException) { return new MonitorData(); }
            catch (ArgumentException) { return new MonitorData(); }
            catch (System.Security.SecurityException) { return new MonitorData(); }
        }

        internal static MonitorData FromJson(string json, DateTime nowUtc)
        {
            var data = new MonitorData();
            if (String.IsNullOrEmpty(json) || json.Length > MaxBytes) return data;
            Row root;
            try
            {
                var serializer = new JavaScriptSerializer { MaxJsonLength = MaxBytes };
                root = serializer.DeserializeObject(json) as Row;
            }
            catch (ArgumentException) { return data; }
            catch (InvalidOperationException) { return data; }
            if (Text(root, "format") != "interlinked-master-snapshot-v1" || Count(root, "version") != 1) return data;
            if (!Fresh(root, "utc", nowUtc, 15))
            {
                data.FeedStatus = "Stale";
                data.ActivityLabel = "Snapshot expired";
                return data;
            }

            var graph = Child(root, "lifecycleGraph");
            var ai = Child(root, "ai");
            bool graphLive = Flag(graph, "available") && Fresh(graph, "observedAt", nowUtc, 180);
            bool aiLive = Flag(ai, "available") && Fresh(ai, "observedAt", nowUtc, 15);
            var observed = Rows(graph, "nodes").Where(node => graphLive &&
                Text(node, "confidence") == "observed" && Fresh(node, "observedAt", nowUtc, 180)).ToList();
            var covered = new HashSet<string>(observed.Select(node => Text(node, "projectId")), StringComparer.Ordinal);
            bool partial = !graphLive || !aiLive || Flag(graph, "partial") || Flag(ai, "partial") || Count(graph, "omittedCount") > 0;
            foreach (var project in Rows(root, "projects"))
            {
                string label = Text(project, "label", Text(project, "id"));
                if (label.Length == 0) continue;
                var subs = Child(project, "subagents");
                var count = Count(subs, "workingCount");
                bool counted = (Text(subs, "status") == "observed" || Text(subs, "status") == "partial") &&
                    Fresh(subs, "observedAt", nowUtc, 180) && count >= 0 && count <= 256;
                data.Projects.Add(new MonitorProject { Label = label, Status = ProjectStatus(project, nowUtc),
                    Subagents = counted ? count.ToString(CultureInfo.InvariantCulture) : Missing });
                partial |= !covered.Contains(Text(project, "id")) || Text(subs, "status") == "partial";
            }
            int chats = observed.Where(node => Text(node, "kind") == "codex_main" && Text(node, "status") == "working")
                .Select(node => Text(node, "nodeId")).Where(id => id.Length > 0).Distinct().Count();
            if (chats > 0 || (graphLive && !partial))
                data.WorkingChats = chats.ToString(CultureInfo.InvariantCulture);
            data.FeedStatus = Flag(root, "demo") ? "Demo" : partial ? "Partial" : "Live";
            var temperatures = Child(root, "temperatures");
            data.Local.Cpu = Temperature(Child(temperatures, "cpu"), nowUtc);
            data.Local.Gpu = Temperature(Child(temperatures, "gpu"), nowUtc);
            if (aiLive)
            {
                foreach (var host in Rows(ai, "hosts"))
                {
                    string id = Text(host, "id");
                    if (id == "local" || id == "msi")
                        ReadModelHost(id == "local" ? data.Local : data.Remote, host, nowUtc);
                }
            }
            data.SetActivity(root, nowUtc, partial);
            return data;
        }

        private static string ProjectStatus(Row project, DateTime now)
        {
            var activity = Child(project, "activity");
            var workspace = Child(project, "workspace");
            string status = !Flag(activity, "stale") && Fresh(activity, "observedAt", now, 180) ? Text(activity, "status") : "";
            string work = Fresh(workspace, "observedAt", now, 15) ? Text(workspace, "status") : "";
            // MASTER validates the check receipt against the current clean Git baseline before export.
            string health = Text(Child(project, "health"), "status");
            if (health == "failed") return "failed";
            if (Waiting(status) || Waiting(work)) return "waiting";
            if (Working(status) || Working(work)) return "working";
            if (status == "interrupted") return "interrupted";
            if (status == "turn_finished" || status == "completed") return "finished";
            if (health == "passed") return "passed";
            if (status == "idle" || work == "idle" || work == "ready") return "idle";
            return "unknown";
        }

        private void SetActivity(Row root, DateTime now, bool partial)
        {
            var violet = Child(root, "violet");
            string report = Flag(violet, "connected") && !Flag(violet, "stale") && Fresh(violet, "observedAt", now, 120)
                ? Text(violet, "activity", Text(violet, "status")) : "";
            if (Projects.Any(p => p.Status == "failed"))
                { VioletState = "failed"; ActivityLabel = "Check failed"; }
            else if (report == "failed")
                { VioletState = "failed"; ActivityLabel = "Violet reported a failure"; }
            else if (Projects.Any(p => p.Status == "waiting") || Waiting(report))
                { VioletState = "waiting"; ActivityLabel = "Needs input"; }
            else if (report == "interrupted")
                { VioletState = "interrupted"; ActivityLabel = "Interrupted"; }
            else if (Working(report) || Projects.Any(p => p.Status == "working") || Local.RunningNodeRequest || Remote.RunningNodeRequest)
                { VioletState = "working"; ActivityLabel = "Working"; }
            else if (report == "idle" || (!partial && Projects.Count > 0 && Projects.All(p => p.Status == "idle" || p.Status == "finished")))
                { VioletState = "idle"; ActivityLabel = "Idle"; }
            else
                ActivityLabel = "Activity unknown";
        }

        private static bool Waiting(string state)
        {
            return state == "waiting" || state == "needs_input" || state == "waiting_for_input" || state == "waiting_on_approval";
        }

        private static bool Working(string state)
        {
            return state == "working" || state == "running" || state == "busy" || state == "editing";
        }

        private static string Temperature(Row field, DateTime now)
        {
            if (Text(field, "status") != "available" || Text(field, "unit") != "C" || !Fresh(field, "observedAt", now, 5)) return Missing;
            object raw = Value(field, "value");
            if (!(raw is int || raw is long || raw is decimal || raw is double)) return Missing;
            double value = Convert.ToDouble(raw, CultureInfo.InvariantCulture);
            return value >= -20 && value <= 150 ? value.ToString("0", CultureInfo.InvariantCulture) + "\u00b0C" : Missing;
        }

        private static void ReadModelHost(MonitorHost view, Row host, DateTime now)
        {
            bool node = Count(host, "modelObservationVersion") == 1;
            bool current = Flag(host, "available") && !Flag(host, "stale") && Fresh(host, "observedAt", now, node ? 5 : 60);
            if (!current)
            {
                if (node && Fresh(host, "lastResidencyAt", now, 30))
                {
                    string last = ModelRoster(host, "lastLoadedModels", "lastAdditionalLoadedCount");
                    if (last != Missing) view.Model = "Last seen: " + last;
                }
                return;
            }
            if (!node || Text(host, "residencyStatus") == "fresh")
                view.Model = ModelRoster(host, "loadedModels", "additionalLoadedCount");
            if (node)
            {
                if (Text(host, "requestStatus") != "observed" || Text(host, "requestCoverage") != "interlinked-node" ||
                    !(Value(host, "modelRequests") is object[])) return;
                var requests = Rows(host, "modelRequests").ToList();
                int running = requests.Count(r => Text(r, "phase") == "running");
                int queued = requests.Count(r => Text(r, "phase") == "queued");
                int inFlight = requests.Count(r => Text(r, "phase") == "in_flight");
                view.RunningNodeRequest = running > 0;
                view.Request = RequestSummary(running, "running", queued, inFlight, "No node call");
            }
            else
            {
                // Legacy producer counts coordinator dispatches, not execution inside the node.
                int pending = Count(host, "runningCount"), queued = Count(host, "queuedCount");
                if (pending >= 0 && queued >= 0)
                    view.Request = RequestSummary(pending, "dispatched", queued, 0, "No coordinator call");
            }
        }

        private static string ModelRoster(Row host, string field, string overflowField)
        {
            if (!(Value(host, field) is object[])) return Missing;
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            string first = null;
            foreach (var model in Rows(host, field))
            {
                string name = Text(model, "id");
                if (name.Length == 0) continue;
                string digest = Text(model, "digest");
                if (!seen.Add(digest.Length > 0 ? "digest:" + digest : "name:" + name)) continue;
                if (first == null) first = name;
            }
            int extra = Math.Max(0, Count(host, overflowField));
            if (first == null) return extra == 0 ? "No models loaded" : Missing;
            long more = (long)seen.Count - 1 + extra;
            return first + (more > 0 ? " +" + more.ToString(CultureInfo.InvariantCulture) : "");
        }

        private static string RequestSummary(int active, string label, int queued, int inFlight, string none)
        {
            var counts = new List<string>();
            if (active > 0) counts.Add(active + " " + label);
            if (queued > 0) counts.Add(queued + " queued");
            if (inFlight > 0) counts.Add(inFlight + " in flight");
            return counts.Count == 0 ? none : String.Join(" \u00b7 ", counts);
        }

        private static bool Fresh(Row row, string field, DateTime now, int seconds)
        {
            DateTimeOffset when;
            if (!DateTimeOffset.TryParse(Text(row, field), CultureInfo.InvariantCulture,
                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out when)) return false;
            double age = (now.ToUniversalTime() - when.UtcDateTime).TotalSeconds;
            return age >= 0 && age <= seconds;
        }

        private static object Value(Row row, string key)
        {
            object value;
            return row != null && row.TryGetValue(key, out value) ? value : null;
        }
        private static Row Child(Row row, string key) { return Value(row, key) as Row; }
        private static string Text(Row row, string key, string fallback = "") { return Value(row, key) as string ?? fallback; }
        private static bool Flag(Row row, string key) { return Object.Equals(Value(row, key), true); }
        private static int Count(Row row, string key)
        {
            object value = Value(row, key);
            return value is int && (int)value >= 0 ? (int)value : -1;
        }
        private static IEnumerable<Row> Rows(Row row, string key)
        {
            var values = Value(row, key) as object[];
            return values == null ? Enumerable.Empty<Row>() : values.OfType<Row>();
        }
    }
}
