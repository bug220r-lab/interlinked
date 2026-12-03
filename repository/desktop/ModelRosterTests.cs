// Synthetic model-visibility and native rendering checks. Never starts Worker.Run,
// a service, USB transport, sensor helper, inventory refresh or inference.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace InterlinkedMaster
{
    internal static class ModelRosterTests
    {
        private static readonly List<string> Checks=new List<string>();
        private static Dictionary<string,object> Obj(params object[] pairs)
        {
            var result=new Dictionary<string,object>();
            for(int i=0;i<pairs.Length;i+=2)result[(string)pairs[i]]=pairs[i+1];
            return result;
        }
        private static string When(double offset=0){return DateTime.UtcNow.AddSeconds(offset).ToString("o",CultureInfo.InvariantCulture);}
        private static void Check(bool value,string label){if(!value)throw new InvalidOperationException(label);Checks.Add(label);}
        private static Dictionary<string,object> Model(string name,string digest){return Obj("id",name,"digest",digest);}
        private static Dictionary<string,object> Host(string id,params Dictionary<string,object>[] models)
        {
            return Obj("id",id,"available",true,"stale",false,"observedAt",When(),"loadedModels",models,"queuedCount",0,"runningCount",0);
        }
        private static Dictionary<string,object> Call(string id,string host,string name,string digest,string phase="request_pending",string role="analysis")
        {
            // Real call observations normally have phaseAt but not observedAt.
            return Obj("id",id,"flowId","fixture:"+id,"origin","assistant","host",host,"modelId",name,"digest",digest,"phase",phase,"role",role,"phaseAt",When());
        }
        private static Dictionary<string,object> Metric(object value)
        {
            return Obj("value",value,"status","available","source","nvidia-smi","observedAt",When());
        }
        private static Dictionary<string,object> State(Dictionary<string,object>[] hosts,Dictionary<string,object>[] calls,int projects=0)
        {
            var rows=new List<Dictionary<string,object>>();var nodes=new List<Dictionary<string,object>>();var titles=Obj();
            for(int i=0;i<projects;i++){
                string id="project-"+i,label=i==0?"TEST INTERLINKED":i==1?"TEST ED-IT Buddy":"TEST Project "+(i+1);
                rows.Add(Obj("id",id,"label",label,"activity",Obj("status","working","stale",false,"observedAt",When()),"health",Obj("status","unknown"),"workspace",Obj("status","unknown")));
                string node="chat-"+i;nodes.Add(Obj("nodeId",node,"kind","codex_main","projectId",id,"status","working","confidence","observed","observedAt",When()));titles[node]=i==0?"Model visibility preview":"Active test chat "+(i+1);
            }
            return Obj("utc",When(),"demo",false,"projects",rows.ToArray(),"violet",Obj("connected",false,"stale",true),"attention",Obj("available",true,"pendingCount",0),"temperatures",Obj(),
                "ai",Obj("available",true,"observedAt",When(),"partial",false,"bootId","model-roster-preview","hosts",hosts,"activeCalls",calls,"flows",new object[0],"pulses",new object[0]),
                "lifecycleGraph",Obj("available",true,"partial",false,"observedAt",When(),"nodes",nodes.ToArray()),
                "coolerDisplay",Obj("observedAt",When(),"activityAvailable",true,"activityPartial",false,"titles",titles,"resources",new[]{
                    Obj("id","local","gpuId","GPU-local-fixture","cpuTemperature",Metric(58),"gpuTemperature",Metric(45),"gpuLoad",Metric(21),"vramUsed",Metric(9.4*1073741824),"vramTotal",Metric(15.9*1073741824)),
                    Obj("id","msi","gpuId","GPU-msi-fixture","cpuTemperature",Metric(63),"gpuTemperature",Metric(48),"gpuLoad",Metric(64),"vramUsed",Metric(4.1*1073741824),"vramTotal",Metric(8.0*1073741824))}));
        }
        private static Dictionary<string,object> Ai(Dictionary<string,object> state){return Values.Obj(state["ai"]);}
        private static Dictionary<string,object> FourStates(int projects=2)
        {
            return State(new[]{Host("local",Model("gemma4:12b-it-q4_K_M","local-loaded")),Host("msi")},new[]{
                Call("queued","local","rnj-1-interlinked:8b","local-queued","queued"),
                Call("working","msi","qwen3.5:4b-q4_K_M","msi-working"),
                Call("reviewing","msi","gemma4:e2b-it-q4_K_M","msi-reviewing","request_pending","reviewer")},projects);
        }
        private static Worker.WebModelRow WithStatus(List<Worker.WebModelRow> rows,string host,string status)
        {
            return rows.Find(delegate(Worker.WebModelRow row){return row.Host==host&&row.Status==status;});
        }
        private static void ContractChecks()
        {
            var state=FourStates();var rows=Worker.WebModelRoster(state);
            Check(rows.Count==4,"All four simultaneous model states retain named rows");
            foreach(string status in new[]{"loaded","queued","working","reviewing"})Check(rows.Exists(delegate(Worker.WebModelRow row){return row.Status==status&&!string.IsNullOrEmpty(row.Name);}),"Named "+status+" model is visible");
            Check(WithStatus(rows,"local","loaded").Loaded,"Loaded residency remains explicit");
            Check(WithStatus(rows,"local","queued").Queued==1&&WithStatus(rows,"local","queued").Working==0,"Queued request is not running work");
            Check(WithStatus(rows,"msi","reviewing").Reviewing==1,"Reviewer request has independent Reviewing state");
            var loadedOnly=State(new[]{Host("local",Model("gemma4:12b","shared"))},new Dictionary<string,object>[0]);
            var config=Obj("layout","violet_web","mode","dashboard");var scene=Worker.BuildWebScene(loadedOnly,config,1);
            Check(Worker.WebModelRoster(loadedOnly).Count==1,"Fresh loaded-only model is retained with zero active projects");
            Check(scene.Groups.Count==0&&scene.Edges.Count==0,"Loaded-only residency invents no project, activity group or relationship");
            var shared=State(new[]{Host("local",Model("first-tag:12b","shared"),Model("alias-tag:12b","shared"))},new[]{
                Call("w","local","first-tag:12b","shared"),Call("q","local","alias-tag:12b","shared","queued"),Call("r","local","first-tag:12b","shared","request_pending","reviewer")});
            rows=Worker.WebModelRoster(shared);
            Check(rows.Count==1,"Model aliases and calls deduplicate by host plus digest");
            Check(rows[0].Loaded&&rows[0].Queued==1&&rows[0].Working==1&&rows[0].Reviewing==1&&rows[0].Status=="reviewing","Mixed residency and call counts survive Reviewing priority");
            string mixed=Worker.WebModelCaption(rows[0]);
            Check(mixed.IndexOf("REVIEW 1",StringComparison.Ordinal)>=0&&mixed.IndexOf("WORK 1",StringComparison.Ordinal)>=0&&mixed.IndexOf("Q1",StringComparison.Ordinal)>=0,"Mixed caption preserves independent Review, Work and Queue counts");
            var queuedOnly=Worker.WebModelRoster(State(new[]{Host("local")},new[]{Call("q1","local","same:4b","queued-two","queued"),Call("q2","local","same:4b","queued-two","queued")}));
            Check(queuedOnly.Count==1&&Worker.WebModelCaption(queuedOnly[0])=="QUEUED · 2","Two queued requests remain counted rather than implied running");
            var both=State(new[]{Host("local",Model("same:4b","same-digest")),Host("msi",Model("same:4b","same-digest"))},new Dictionary<string,object>[0]);
            rows=Worker.WebModelRoster(both);Check(rows.Count==2&&rows[0].Id!=rows[1].Id,"Same digest on two hosts has two independent identities");
            var retag=State(new[]{Host("local",Model("mutable:8b","new-digest"))},new[]{Call("old","local","mutable:8b","old-digest")});
            rows=Worker.WebModelRoster(retag);Check(rows.Count==2&&rows.Exists(delegate(Worker.WebModelRow row){return row.Status=="loaded";})&&rows.Exists(delegate(Worker.WebModelRow row){return row.Status=="working";}),"Fresh retagged residency cannot replace an older active digest");
            var fallback=State(new[]{Host("local",Model("no-digest:4b",""),Model("no-digest:4b",""))},new[]{Call("f","local","no-digest:4b","","queued")});
            rows=Worker.WebModelRoster(fallback);Check(rows.Count==1&&rows[0].Loaded&&rows[0].Queued==1,"Absent digest falls back to exact host plus model tag");
            var oldHost=Host("local",Model("resident:4b","old-resident"));oldHost["observedAt"]=When(-61);
            var freshCall=State(new[]{oldHost},new[]{Call("fresh","local","active:4b","fresh-call")});
            rows=Worker.WebModelRoster(freshCall);Check(rows.Count==1&&rows[0].Status=="working"&&!rows[0].Loaded,"Stale inventory disappears while independently fresh request remains");
            oldHost=Host("local",Model("resident:4b","old-resident"));oldHost["stale"]=true;
            Check(Worker.WebModelRoster(State(new[]{oldHost},new Dictionary<string,object>[0])).Count==0,"Explicitly stale inventory is excluded");
            oldHost=Host("local",Model("resident:4b","old-resident"));oldHost["available"]=false;
            Check(Worker.WebModelRoster(State(new[]{oldHost},new Dictionary<string,object>[0])).Count==0,"Unavailable host does not claim Loaded residency");
            var countHost=Host("local");countHost["runningCount"]=8;countHost["queuedCount"]=5;
            Check(Worker.WebModelRoster(State(new[]{countHost},new Dictionary<string,object>[0])).Count==0,"Aggregate host counts do not identify a model or imply activity");
            Check(Worker.WebModelRoster(State(new[]{Host("foreign",Model("unknown:4b","unknown"))},new[]{Call("unknown","foreign","unknown:4b","unknown")})).Count==0,"Unknown hosts are rejected");
            foreach(string phase in new[]{"not_a_phase","review_pending","ready_for_review","result_ready","completed","cancelled","waiting"}){
                var nonExecuting=State(new[]{Host("local",Model("resident:4b","resident"))},new[]{Call("non-running","local","resident:4b","resident",phase,"reviewer")});rows=Worker.WebModelRoster(nonExecuting);
                Check(rows.Count==1&&rows[0].Status=="loaded"&&rows[0].Reviewing==0,"Non-executing reviewer phase does not become Reviewing: "+phase);
                using(var worker=new Worker()){
                    var cards=worker.LayoutWebModels(Worker.BuildWebScene(nonExecuting,config,1),rows,1);var hostCard=cards.Find(delegate(Worker.WebCard card){return card.Host=="local";});Check(hostCard!=null&&hostCard.Status=="loaded","Integrated host card preserves Loaded for non-executing reviewer: "+phase);
                    using(var a=worker.DrawFrame(nonExecuting,config,1.1))using(var b=worker.DrawFrame(nonExecuting,config,1.6))Check(SamePixels(a,b,new Rectangle(16,340,214,18)),"Integrated non-executing model has no working particles: "+phase);
                }
            }
            foreach(string phase in new[]{"waiting","review_pending","ready_for_review"}){
                var waitingState=State(new[]{Host("local")},new Dictionary<string,object>[0]);Ai(waitingState)["flows"]=new[]{Obj("id","human-review","origin","assistant","phase",phase,"phaseAt",When(),"observedAt",When(),"model",Obj("host","local","modelId","selected:4b","digest","selected"))};
                using(var worker=new Worker()){
                    var card=worker.LayoutWebModels(Worker.BuildWebScene(waitingState,config,1),Worker.WebModelRoster(waitingState),1).Find(delegate(Worker.WebCard value){return value.Host=="local";});Check(card!=null&&card.Status!="working"&&card.Status!="reviewing"&&card.Status!="loaded"&&card.Status!="finished","Human-review stage implies neither inference, residency nor completion: "+phase);string caption=(card.Body??"")+" "+(card.Summary??"");Check(caption.IndexOf("WORK DONE",StringComparison.OrdinalIgnoreCase)<0&&caption.IndexOf("FINISHED",StringComparison.OrdinalIgnoreCase)<0&&caption.IndexOf("LOADED",StringComparison.OrdinalIgnoreCase)<0,"Selected review model has a neutral truthful caption without residency: "+phase);
                }
            }
            var queuedReviewer=State(new[]{Host("msi")},new[]{Call("review-queue","msi","review:4b","review-digest","queued","reviewer")});
            rows=Worker.WebModelRoster(queuedReviewer);Check(rows.Count==1&&rows[0].Status=="queued"&&rows[0].Reviewing==0,"Queued reviewer remains Queued until request starts");
            var expiredCall=Call("old","local","old:4b","old");expiredCall["phaseAt"]=When(-181);
            Check(Worker.WebModelRoster(State(new[]{Host("local")},new[]{expiredCall})).Count==0,"Expired standalone request disappears");
            var longRequest=Call("long","local","long:4b","long");longRequest["phaseAt"]=When(-240);
            var longState=State(new[]{Host("local")},new[]{longRequest});
            Ai(longState)["flows"]=new[]{Obj("id","fixture:long","origin","assistant","phase","working","phaseAt",When(-240),"observedAt",When())};
            rows=Worker.WebModelRoster(longState);Check(rows.Count==1&&rows[0].Status=="working","Long request remains working while its matching parent flow is freshly observed");
            Values.Rows(Ai(longState)["flows"])[0]["observedAt"]=When(-181);
            Check(Worker.WebModelRoster(longState).Count==0,"Expired request loses visibility when its parent flow also expires");
            var future=Call("future","local","future:4b","future");future["phaseAt"]=When(10);
            Check(Worker.WebModelRoster(State(new[]{Host("local")},new[]{future})).Count==0,"Future-dated standalone call is excluded");
            var explicitStale=Call("stale","local","stale:4b","stale");explicitStale["stale"]=true;
            var staleCallState=State(new[]{Host("local")},new[]{explicitStale});Ai(staleCallState)["flows"]=new[]{Obj("id","fixture:stale","phase","working","observedAt",When())};
            Check(Worker.WebModelRoster(staleCallState).Count==0,"Explicit stale call cannot borrow freshness from a current parent");
            var stale=FourStates();Ai(stale)["observedAt"]=When(-16);Check(Worker.WebModelRoster(stale).Count==0,"Stale AI summary suppresses all model rows");
            stale=FourStates();stale["utc"]=When(-16);Check(Worker.WebModelRoster(stale).Count==0,"Stale snapshot suppresses all model rows");
            stale=FourStates();Ai(stale)["available"]=false;Check(Worker.WebModelRoster(stale).Count==0,"Unavailable activity feed suppresses all model rows");
        }
        private static void Render(string directory,string name,Dictionary<string,object> state,string atlas)
        {
            var config=Obj("layout","violet_web","mode","dashboard","fps",30);if(atlas!=null)config["violetAtlasPath"]=atlas;
            using(var worker=new Worker())using(var image=worker.DrawFrame(state,config,1.1)){
                Check(image.Width==480&&image.Height==480,"Native 480 x 480 render: "+name);
                image.Save(Path.Combine(directory,name+".png"),ImageFormat.Png);
            }
            File.WriteAllText(Path.Combine(directory,name+"-state.json"),new JavaScriptSerializer().Serialize(state),new UTF8Encoding(false));
        }
        private static bool SamePixels(Bitmap first,Bitmap second,Rectangle area)
        {
            for(int y=area.Top;y<area.Bottom;y++)for(int x=area.Left;x<area.Right;x++)if(first.GetPixel(x,y).ToArgb()!=second.GetPixel(x,y).ToArgb())return false;
            return true;
        }
        private static void MotionChecks(string atlas)
        {
            var state=FourStates();var config=Obj("layout","violet_web","mode","dashboard");if(atlas!=null)config["violetAtlasPath"]=atlas;
            using(var worker=new Worker())using(var first=worker.DrawFrame(state,config,1.1))using(var second=worker.DrawFrame(state,config,1.6)){
                Check(SamePixels(first,second,new Rectangle(16,340,214,18)),"Loaded and Queued model bodies and borders stay stationary below pulsing host headings");
                Check(!SamePixels(first,second,new Rectangle(246,340,214,18)),"Working and Reviewing roster borders animate");
                Check(SamePixels(first,second,new Rectangle(16,390,444,74)),"Model particles never enter machine-resource values, meters or dividers");
            }
        }
        [STAThread] private static int Main(string[] args)
        {
            Console.OutputEncoding=new UTF8Encoding(false);
            try{
                if(args.Length<1||args.Length>2)throw new ArgumentException("Supply an absent output directory and optional approved atlas path.");
                string directory=Path.GetFullPath(args[0]),atlas=args.Length==2?Path.GetFullPath(args[1]):null;
                if(Directory.Exists(directory)||File.Exists(directory))throw new IOException("Use an absent output directory.");Directory.CreateDirectory(directory);
                ContractChecks();MotionChecks(atlas);
                Render(directory,"simulated-four-states",FourStates(),atlas);
                Render(directory,"simulated-six-projects",FourStates(6),atlas);
                Render(directory,"simulated-twelve-projects",FourStates(12),atlas);
                Render(directory,"simulated-loaded-only",State(new[]{Host("local",Model("gemma4:12b-it-q4_K_M","loaded-one")),Host("msi",Model("qwen3.5:4b-q4_K_M","loaded-two"))},new Dictionary<string,object>[0]),atlas);
                var longNames=FourStates();Ai(longNames)["hosts"]=new[]{Host("local",Model("hf.co/VeryLongProvider/VeryLongModelNameWithManySegments:12b-it-q4_K_M","long")),Host("msi")};
                Render(directory,"simulated-long-names",longNames,atlas);
                var stale=FourStates();stale["utc"]=When(-30);Render(directory,"simulated-stale",stale,atlas);
                var report=Obj("ok",true,"checks",Checks,"synthetic",true,"nativeResolution",new[]{480,480},"installedStateChanged",false,"hardwareTested",false,"inferenceRequested",false);
                var json=new JavaScriptSerializer().Serialize(report);File.WriteAllText(Path.Combine(directory,"model-roster-report.json"),json,new UTF8Encoding(false));Console.WriteLine(json);return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
