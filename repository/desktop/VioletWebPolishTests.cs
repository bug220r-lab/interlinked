// Isolated native display fixtures. This entry point never calls Worker.Run,
// opens USB, starts sensors, polls models or writes installed application state.
using System;
using System.Collections.Generic;
using System.Collections;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using System.Web.Script.Serialization;

namespace InterlinkedMaster
{
    internal static class VioletWebPolishTests
    {
        private static readonly List<string> Checks=new List<string>();
        private static string routeCollision="";
        private static Dictionary<string,object> Obj(params object[] values){var row=new Dictionary<string,object>();for(int i=0;i<values.Length;i+=2)row[(string)values[i]]=values[i+1];return row;}
        private static string When(double offset=0){return DateTime.UtcNow.AddSeconds(offset).ToString("o",CultureInfo.InvariantCulture);}
        private static void Need(bool value,string label){if(!value)throw new InvalidOperationException(label);Checks.Add(label);}
        private static Dictionary<string,object> Metric(object value){return Obj("value",value,"status","available","source","synthetic-native-fixture","observedAt",When());}
        private static Dictionary<string,object> Config(string atlas=null){var result=Obj("layout","violet_web","mode","dashboard","fps",30,"diagnostic",false);if(atlas!=null)result["violetAtlasPath"]=atlas;return result;}
        private static Dictionary<string,object> State(int count,int chatsPerProject=3,bool models=true)
        {
            string[] labels={"INTERLINKED","ED-IT Buddy","MW5 MOD","The Stats","CAR_FLIPPIN","TEST Audio","TEST Media","TEST Tools","TEST Assets","TEST Sensors","TEST Review","TEST Build","TEST Overflow A","TEST Overflow B"};
            var projects=new List<Dictionary<string,object>>();var nodes=new List<Dictionary<string,object>>();var titles=Obj();
            for(int p=0;p<count;p++){
                string id="project-"+p.ToString("00",CultureInfo.InvariantCulture);
                projects.Add(Obj("id",id,"label",labels[p],"activity",Obj("status","working","stale",false,"observedAt",When()),"health",Obj("status","unknown"),"workspace",Obj("status","unknown")));
                for(int c=0;c<chatsPerProject;c++){
                    string chat="chat-"+p+"-"+c;nodes.Add(Obj("nodeId",chat,"kind","codex_main","projectId",id,"status","working","confidence","observed","observedAt",When()));titles[chat]=p==0&&c==0?"Polish the dynamic Violet Web":p==1&&c==0?"Plan band audio indexing":"Project "+(p+1)+" active chat "+(c+1);
                    if(c==0)for(int child=0;child<1+p%3;child++){string childId="child-"+p+"-"+child;nodes.Add(Obj("nodeId",childId,"kind","codex_child","parentNodeId",chat,"projectId",id,"status","working","confidence","observed","observedAt",When()));titles[childId]="Project "+(p+1)+" child task "+(child+1);}
                }
            }
            var hosts=new[]{Obj("id","local","available",true,"stale",false,"observedAt",When(),"loadedModels",models?new[]{Obj("id","gemma4:12b-it-q4_K_M","digest","fixture-gemma")}:new object[0]),Obj("id","msi","available",true,"stale",false,"observedAt",When(),"loadedModels",models?new[]{Obj("id","qwen3.5:4b-q4_K_M","digest","fixture-qwen")}:new object[0])};
            var calls=models?new[]{Obj("id","model-work","flowId","fixture-model-work","origin","assistant","host","local","modelId","gemma4:12b-it-q4_K_M","digest","fixture-gemma","role","analysis","phase","request_pending","phaseAt",When()),Obj("id","model-review","flowId","fixture-model-review","origin","assistant","host","msi","modelId","qwen3.5:4b-q4_K_M","digest","fixture-qwen","role","reviewer","phase","request_pending","phaseAt",When())}:new Dictionary<string,object>[0];
            return Obj("utc",When(),"demo",false,"projects",projects.ToArray(),"attention",Obj("available",true,"pendingCount",0),"violet",Obj("connected",false,"stale",true),"temperatures",Obj(),
                "lifecycleGraph",Obj("available",true,"partial",false,"observedAt",When(),"nodes",nodes.ToArray()),
                "ai",Obj("available",true,"partial",false,"observedAt",When(),"bootId","native-polish-fixture","hosts",hosts,"activeCalls",calls,"flows",new object[0],"pulses",new object[0]),
                "coolerDisplay",Obj("observedAt",When(),"activityAvailable",true,"activityPartial",false,"titles",titles,"resources",new[]{
                    Obj("id","local","gpuId","fixture-local-primary","cpuTemperature",Metric(60),"gpuTemperature",Metric(43),"gpuLoad",Metric(37),"vramUsed",Metric(9.4*1073741824),"vramTotal",Metric(15.9*1073741824)),
                    Obj("id","msi","gpuId","fixture-msi-primary","cpuTemperature",Metric(63),"gpuTemperature",Metric(45),"gpuLoad",Metric(67),"vramUsed",Metric(5.1*1073741824),"vramTotal",Metric(8.0*1073741824))}));
        }
        private static void ChildDetailChecks()
        {
            var state=State(3,3,false);var graph=Graph(state);for(int c=1;c<5;c++){string id="detail-"+c;graph.Add(Obj("nodeId",id,"kind","codex_child","parentNodeId","chat-0-0","projectId","project-00","status","working","confidence","observed","observedAt",When()));Values.Obj(Values.Obj(state["coolerDisplay"])["titles"])[id]="Named private child "+c;}ReplaceGraph(state,graph);
            using(var worker=new Worker()){
                var scene=Worker.BuildWebScene(state,Config(),1);scene.FocusGroupId="project:project-00";var cards=worker.LayoutWeb(scene,1);var details=cards.FindAll(delegate(Worker.WebCard card){return card.Role=="CHILD_DETAIL";});Need(details.Count==3,"Three-project focused child area shows up to three actual subagents");
                foreach(var card in details){var node=scene.Nodes.Find(delegate(Worker.WebNode n){return n.Id==card.NodeId;});Need(node!=null&&card.Label==node.Label&&card.GroupId=="project:project-00","Child detail preserves its private title and project ownership: "+card.NodeId);Need(card.Bounds.Left==310&&card.Bounds.Top>=201&&card.Bounds.Bottom<=271,"Child detail uses the approved free third-project quadrant: "+card.NodeId);Need(scene.Edges.Exists(delegate(Worker.WebEdge edge){return edge.Kind=="parent"&&edge.To==card.NodeId;}),"Named child detail has a confirmed parent relationship: "+card.NodeId);}
                Need(cards.Exists(delegate(Worker.WebCard card){return card.Role=="CHILD_HEADER"&&card.Label.IndexOf("INTERLINKED",StringComparison.Ordinal)>=0&&card.HiddenCount==2;}),"Child header names its owner and explicitly counts overflow");
            }
            foreach(string mode in new[]{"zero","orphan","source"})using(var worker=new Worker()){
                var current=State(3,3,mode=="source");var rows=Graph(current);if(mode=="zero")rows.RemoveAll(delegate(Dictionary<string,object> row){return Values.Text(row,"kind")=="codex_child";});else if(mode=="orphan")foreach(var row in rows)if(Values.Text(row,"kind")=="codex_child")row["parentNodeId"]="missing-parent";ReplaceGraph(current,rows);var scene=Worker.BuildWebScene(current,Config(),1);scene.FocusGroupId=mode=="source"?scene.Groups.Find(delegate(Worker.WebGroup group){return group.Kind=="source";}).Id:"project:project-00";
                if(mode=="source"){var source=scene.Groups.Find(delegate(Worker.WebGroup group){return group.Kind=="source";});source.Status="test_failed";foreach(var n in source.Items)if(n.Kind!="model")n.Status="test_failed";}
                var cards=worker.LayoutWeb(scene,1);Need(!cards.Exists(delegate(Worker.WebCard card){return card.Role=="CHILD_DETAIL"||card.Role=="CHILD_HEADER";}),"No borrowed or invented focused child details for "+mode+" case");
                if(mode=="orphan")Need(!scene.Edges.Exists(delegate(Worker.WebEdge edge){return edge.Kind=="parent";}),"Orphan child observations never receive an inferred parent connection");
            }
        }
        private static List<Dictionary<string,object>> Graph(Dictionary<string,object> state){return Values.Rows(Values.Get(Values.Obj(state["lifecycleGraph"]),"nodes"));}
        private static Dictionary<string,object> Node(Dictionary<string,object> state,string id){return Graph(state).Find(delegate(Dictionary<string,object> n){return Values.Text(n,"nodeId")==id;});}
        private static void ReplaceGraph(Dictionary<string,object> state,List<Dictionary<string,object>> rows){Values.Obj(state["lifecycleGraph"])["nodes"]=rows.ToArray();}
        private static void NoProjectActivity(Dictionary<string,object> state){foreach(var row in Values.Rows(state["projects"]))Values.Obj(row["activity"])["status"]="idle";}
        private static bool Same(Bitmap a,Bitmap b,Rectangle area){for(int y=area.Top;y<area.Bottom;y++)for(int x=area.Left;x<area.Right;x++)if(a.GetPixel(x,y).ToArgb()!=b.GetPixel(x,y).ToArgb())return false;return true;}
        private static void RefreshFixture(Dictionary<string,object> state)
        {
            state["utc"]=When();Values.Obj(state["ai"])["observedAt"]=When();foreach(var row in Graph(state))if(Values.Text(row,"status")!="turn_finished")row["observedAt"]=When();
            foreach(var resource in Values.Rows(Values.Obj(state["coolerDisplay"])["resources"]))foreach(string field in new[]{"cpuTemperature","gpuTemperature","gpuLoad","vramUsed","vramTotal"})if(resource.ContainsKey(field))Values.Obj(resource[field])["observedAt"]=When();
        }
        private static List<Worker.WebCard> ProjectCards(List<Worker.WebCard> cards){return cards.FindAll(delegate(Worker.WebCard c){return c.Role=="PROJECT"&&!c.Badge;});}
        private static bool Covers(List<Worker.WebCard> cards,string id){return cards.Exists(delegate(Worker.WebCard c){return c.Nodes.Contains(id);});}
        private static void SceneChecks()
        {
            var config=Config();
            foreach(int count in new[]{0,1,2,3,6,7,12})using(var worker=new Worker()){
                var state=State(count);var scene=Worker.BuildWebScene(state,config,1);var cards=worker.LayoutWeb(scene,1);var projectCards=ProjectCards(cards);
                Need(projectCards.Count==count,"Every project identity has a single native card at count "+count);
                Need(scene.PageCount==1,"No hardware pages at project count "+count);
                for(int p=0;p<count;p++)for(int c=0;c<3;c++)Need(Covers(cards,"codex:chat-"+p+"-"+c),"Fresh chat is represented under its project: "+count+"/"+p+"/"+c);
                foreach(var card in projectCards)Need(card.Bounds.Top>=49&&card.Bounds.Bottom<322&&card.Bounds.Left>=14&&card.Bounds.Right<=466,"Project geometry leaves model/resource space: "+count+"/"+card.GroupId);
            }
            using(var worker=new Worker()){
                var state=State(2,8);var scene=Worker.BuildWebScene(state,config,1);var cards=worker.LayoutWeb(scene,1);
                for(int p=0;p<2;p++)for(int c=0;c<8;c++)Need(Covers(cards,"codex:chat-"+p+"-"+c),"Expanded overflow retains chat identity "+p+"/"+c);
                Need(ProjectCards(cards).TrueForAll(delegate(Worker.WebCard c){return c.HiddenCount>0&&c.ItemCount==8;}),"Expanded overflow remains explicit rather than silently dropping chat names");
            }
            using(var worker=new Worker()){
                var overflow=State(14,1,false);Node(overflow,"chat-13-0")["status"]="test_failed";var scene=Worker.BuildWebScene(overflow,config,1);var cards=worker.LayoutWeb(scene,1);Need(ProjectCards(cards).Count==12,"Native view caps project cards at twelve without paging");Need(ProjectCards(cards).Exists(delegate(Worker.WebCard c){return c.GroupId=="project:project-13";}),"Urgent project beyond the ordinary first twelve remains visible");Need(worker.WebProjectOverflow==2&&cards.Exists(delegate(Worker.WebCard c){return c.GroupId=="coverage"&&c.HiddenCount==2;}),"Two omitted active projects are explicitly disclosed");
            }
            var expired=State(1,3,false);NoProjectActivity(expired);var graph=Graph(expired);graph[0]["confidence"]="stale";graph[1]["observedAt"]=When(-181);ReplaceGraph(expired,graph);
            var staleScene=Worker.BuildWebScene(expired,config,1);Need(!staleScene.Nodes.Exists(delegate(Worker.WebNode n){return n.Id=="codex:chat-0-0";}),"Explicitly stale chat disappears");Need(!staleScene.Nodes.Exists(delegate(Worker.WebNode n){return n.Id=="codex:child-0-0";}),"Expired child observation disappears");
            var codex=State(3,3,false);var codexScene=Worker.BuildWebScene(codex,config,1);Need(!codexScene.Edges.Exists(delegate(Worker.WebEdge e){return e.Kind=="inference"||e.Kind=="bridge";}),"Codex membership creates no inferred model or Violet control edges");
            var orphan=Graph(codex);orphan.Add(Obj("nodeId","orphan","kind","codex_child","projectId","project-00","parentNodeId","unknown","status","working","observedAt",When(),"confidence","observed"));ReplaceGraph(codex,orphan);codexScene=Worker.BuildWebScene(codex,config,1);Need(!codexScene.Edges.Exists(delegate(Worker.WebEdge e){return e.Kind=="parent"&&e.To=="codex:orphan";}),"Unknown Codex parent remains unconnected");
            using(var worker=new Worker()){
                var first=worker.LayoutWeb(Worker.BuildWebScene(State(6),config,1),1);var smaller=State(4);var next=worker.LayoutWeb(Worker.BuildWebScene(smaller,config,2),2);
                foreach(var card in ProjectCards(next)){var old=first.Find(delegate(Worker.WebCard c){return c.Role=="PROJECT"&&c.GroupId==card.GroupId;});Need(old!=null&&old.Bounds==card.Bounds,"Surviving identity retains its project slot: "+card.GroupId);}
                var dense=ProjectCards(worker.LayoutWeb(Worker.BuildWebScene(State(7),config,3),3));Need(dense.TrueForAll(delegate(Worker.WebCard c){return c.Dense;}),"Dense mode starts immediately at seven projects");
                var held=ProjectCards(worker.LayoutWeb(Worker.BuildWebScene(smaller,config,4),4));Need(held.TrueForAll(delegate(Worker.WebCard c){return c.Dense;}),"Density downshift holds during the eight-second guard");
                var down=ProjectCards(worker.LayoutWeb(Worker.BuildWebScene(smaller,config,12.01),12.01));Need(down.TrueForAll(delegate(Worker.WebCard c){return !c.Dense;}),"Density downshift occurs after eight continuously stable seconds");
            }
            using(var worker=new Worker()){
                var first=worker.LayoutWeb(Worker.BuildWebScene(State(6),config,1),1);var late=State(6);var projectRows=Values.Rows(late["projects"]);projectRows.RemoveRange(0,3);late["projects"]=projectRows.ToArray();var nodeRows=Graph(late);nodeRows.RemoveAll(delegate(Dictionary<string,object> row){string id=Values.Text(row,"projectId");return id=="project-00"||id=="project-01"||id=="project-02";});ReplaceGraph(late,nodeRows);
                var scene=Worker.BuildWebScene(late,config,2);worker.LayoutWeb(scene,2);var held=worker.LayoutWeb(scene,9.99);Need(ProjectCards(held).TrueForAll(delegate(Worker.WebCard c){return c.Bounds.Height==22;}),"Late-slot survivors retain compact geometry until eight stable seconds");var down=worker.LayoutWeb(scene,10.01);foreach(var card in down)Need(card.Bounds.Top>=49&&card.Bounds.Bottom<322,"Expanded three-project survivors stay above model cards: "+card.GroupId+"/"+card.Role);
                var ordered=ProjectCards(down);ordered.Sort(delegate(Worker.WebCard a,Worker.WebCard b){int y=a.Bounds.Top.CompareTo(b.Bounds.Top);return y!=0?y:a.Bounds.Left.CompareTo(b.Bounds.Left);});Need(ordered[0].GroupId=="project:project-03"&&ordered[1].GroupId=="project:project-04"&&ordered[2].GroupId=="project:project-05","Late-slot compaction preserves surviving project order");
            }
            using(var worker=new Worker()){
                var scene=Worker.BuildWebScene(State(2,8,false),config,0);scene.FocusGroupId="project:project-00";var initial=worker.LayoutWeb(scene,0);var stable=initial.FindAll(delegate(Worker.WebCard c){return c.Role=="CHAT"&&!c.OverflowSpotlight;});var seen=new HashSet<string>();
                bool labelsTruthful=true,slotsStable=true;for(int step=0;step<60;step++){var cards=worker.LayoutWeb(scene,step*.7);foreach(var card in cards)if(card.Role=="CHAT"){seen.Add(card.NodeId);if(card.Label!=scene.Nodes.Find(delegate(Worker.WebNode node){return node.Id==card.NodeId;}).Label)labelsTruthful=false;}foreach(var original in stable){var retained=cards.Find(delegate(Worker.WebCard c){return c.Role=="CHAT"&&c.NodeId==original.NodeId&&!c.OverflowSpotlight;});if(retained==null||retained.Bounds!=original.Bounds)slotsStable=false;}}
                Need(labelsTruthful,"Visible overflow rows retain their actual chat titles");Need(slotsStable,"Ordinary chat slots stay fixed while the explicit overflow row rotates");
                Need(seen.Count==16,"Every overflow chat name becomes visible even while another project holds focus");
            }
            var failure=State(1,1,false);NoProjectActivity(failure);var failing=Node(failure,"chat-0-0");failing["status"]="test_failed";failing["observedAt"]=When();var failureScene=Worker.BuildWebScene(failure,config,1);Need(failureScene.Groups.Exists(delegate(Worker.WebGroup g){return g.Status=="test_failed";}),"Fresh unresolved failure is retained");failing["status"]="working";failureScene=Worker.BuildWebScene(failure,config,2);Need(!failureScene.Nodes.Exists(delegate(Worker.WebNode n){return n.Status=="test_failed";}),"Source retry clears the retained failure");failing["status"]="test_failed";failing["observedAt"]=When(-181);failureScene=Worker.BuildWebScene(failure,config,3);Need(!failureScene.Nodes.Exists(delegate(Worker.WebNode n){return n.Status=="test_failed";}),"Stale unresolved failure cannot keep moving");
            var done=State(1,1,false);NoProjectActivity(done);Node(done,"chat-0-0")["status"]="turn_finished";Node(done,"chat-0-0")["observedAt"]=When(-2.8);Need(Worker.BuildWebScene(done,config,1).Nodes.Exists(delegate(Worker.WebNode n){return n.Status=="finished";}),"Completion remains visible before the three-second boundary");Node(done,"chat-0-0")["observedAt"]=When(-3.2);done["utc"]=When();Need(!Worker.BuildWebScene(done,config,2).Nodes.Exists(delegate(Worker.WebNode n){return n.Status=="finished";}),"Polling cannot renew a completed event after three seconds");using(var replacement=new Worker())Need(!replacement.LayoutWeb(Worker.BuildWebScene(done,config,1),1).Exists(delegate(Worker.WebCard c){return c.Status=="finished";}),"Worker replacement cannot resurrect an expired completion");
            foreach(double age in new[]{1.0,4.0})foreach(string kind in new[]{"request_sent","response_received","result_read"}){
                var terminal=State(1,0,false);NoProjectActivity(terminal);var ai=Values.Obj(terminal["ai"]);string at=When(-age);ai["flows"]=new[]{Obj("id","terminal-task","origin","assistant","projectId","project-00","phase","completed","phaseAt",at,"terminalAt",at,"observedAt",When(),"model",Obj("host","local","modelId","gemma4:12b","digest","terminal-model"))};ai["pulses"]=new[]{Obj("id","pulse-"+kind,"flowId","terminal-task","origin","assistant","projectId","project-00","host","local","modelId","gemma4:12b","digest","terminal-model","role","analysis","kind",kind,"occurredAt",When(-.1))};var terminalScene=Worker.BuildWebScene(terminal,config,1);Need(Worker.WebWorkload(terminalScene)==0,"Terminal flow cannot regain working task count from a recent "+kind+" pulse at age "+age);if(age>=3)Need(!terminalScene.Nodes.Exists(delegate(Worker.WebNode n){return n.Status=="finished";}),"Recent "+kind+" retrieval/traffic cannot replay an expired completion");
            }
        }
        private static void CompletionBoundaryChecks()
        {
            var method=typeof(Worker).GetMethod("WebCompletionFresh",BindingFlags.Static|BindingFlags.NonPublic,null,new[]{typeof(string),typeof(DateTime)},null);Need(method!=null,"Completion boundary has an explicit testable time contract");DateTime now=new DateTime(2026,11,3,0,0,0,DateTimeKind.Utc);
            Func<double,bool> fresh=delegate(double seconds){return (bool)method.Invoke(null,new object[]{now.AddTicks(-(long)Math.Round(seconds*TimeSpan.TicksPerSecond)).ToString("o",CultureInfo.InvariantCulture),now});};
            Need(fresh(0),"Completion is visible at its transition");Need(fresh(2.9999999),"Completion is visible on the last tick before three seconds");Need(!fresh(3),"Completion expires at the exact three-second boundary");Need(!fresh(3.0000001),"Completion remains expired after the boundary");Need(!fresh(-.1),"Future terminal events are not displayed");
        }
        private static void WorkloadChecks()
        {
            var workload=typeof(Worker).GetMethod("WebWorkload",BindingFlags.Static|BindingFlags.NonPublic);var targetSpeed=typeof(Worker).GetMethod("WebTargetSpeed",BindingFlags.Static|BindingFlags.NonPublic);var targetDensity=typeof(Worker).GetMethod("WebTargetDensity",BindingFlags.Static|BindingFlags.NonPublic);Need(workload!=null&&targetSpeed!=null&&targetDensity!=null,"Task-driven particle metrics are observable without rendering");
            Func<int,double> speed=delegate(int n){return (double)targetSpeed.Invoke(null,new object[]{n});};Func<int,double> density=delegate(int n){return (double)targetDensity.Invoke(null,new object[]{n});};
            Need(speed(0)==0&&density(0)==0,"No active task targets zero working traffic");double lastSpeed=0,lastDensity=0;foreach(int n in new[]{1,3,6,12,18,40,100}){double s=speed(n),d=density(n);Need(s>=lastSpeed&&d>=lastDensity,"Particle intensity grows monotonically with workload "+n);Need(s<=150.0001&&d<=1.800001,"Particle intensity stays within the approved ceiling "+n);lastSpeed=s;lastDensity=d;}
            Need(Math.Abs(speed(18)-150)<.001&&Math.Abs(density(18)-1.8)<.0001,"Crowded work reaches the selected speed and density ceiling");
            var pure=State(2,3,false);var scene=Worker.BuildWebScene(pure,Config(),1);int count=(int)workload.Invoke(null,new object[]{scene});Need(count==9,"Workload counts six chats and three confirmed subagents once");
            var doubled=State(2,3,true);var ai=Values.Obj(doubled["ai"]);var calls=Values.Rows(ai["activeCalls"]);calls.Add(calls[0]);ai["activeCalls"]=calls.ToArray();int withModels=(int)workload.Invoke(null,new object[]{Worker.BuildWebScene(doubled,Config(),1)});Need(withModels<=count+2,"Duplicate call/model representations do not multiply task intensity");
            using(var worker=new Worker()){
                var empty=Worker.BuildWebScene(State(0,0,false),Config(),0);worker.UpdateWebTraffic(empty,0);double origin=worker.WebTrafficDistance;worker.UpdateWebTraffic(scene,.5);double middle=worker.WebTrafficDistance;worker.UpdateWebTraffic(scene,1);double later=worker.WebTrafficDistance;
                Need(origin==0&&middle>origin&&later>middle,"Particle travel integrates forward through a rising workload");Need(worker.WebTrafficSpeed>0&&worker.WebTrafficSpeed<150&&worker.WebTrafficDensity>0&&worker.WebTrafficDensity<1.8,"Workload changes ease within the selected intensity limits");worker.UpdateWebTraffic(empty,1.0001);Need(worker.WebTrafficDistance>=later&&worker.WebTrafficDistance-later<1,"Workload decline cannot teleport particle travel");
            }
        }
        private static void RouteChecks()
        {
            var hub=typeof(Worker).GetMethod("WebModelHubRoute",BindingFlags.Static|BindingFlags.NonPublic);var host=typeof(Worker).GetMethod("WebModelHostRoute",BindingFlags.Static|BindingFlags.NonPublic);Need(hub!=null&&host!=null,"Decorative model associations expose their native attachment paths");
            foreach(string id in new[]{"local","msi"}){
                float center=id=="local"?123:353;var toViolet=(PointF[])hub.Invoke(null,new object[]{id});var toMachine=(PointF[])host.Invoke(null,new object[]{id});Need(toViolet.Length>=2&&toMachine.Length>=2,"Both model associations have native routes for "+id);
                Need(Math.Abs(toViolet[0].X-center)<.01&&Math.Abs(toViolet[0].Y-322)<.01,"Model-to-Violet association starts at its actual host-model border "+id);Need(toViolet[toViolet.Length-1]==new PointF(240,245),"Model association terminates under the original Violet artwork "+id);
                Need(toMachine[0]==new PointF(center,358)&&toMachine[toMachine.Length-1]==new PointF(center,370),"Model-to-machine association joins the two exact card borders "+id);
            }
            var projectRoute=typeof(Worker).GetMethod("ProjectHubRouteAvoiding",BindingFlags.Static|BindingFlags.NonPublic);Need(projectRoute!=null,"Project association routing retains an obstacle-aware path contract");
            foreach(int count in new[]{6,12})using(var worker=new Worker()){
                var state=State(count);var scene=Worker.BuildWebScene(state,Config(),1);var cards=worker.LayoutWeb(scene,1);Need(cards.Exists(delegate(Worker.WebCard c){return c.Badge;}),"Association obstacle fixture contains the source strip at "+count+" projects");
                foreach(var card in ProjectCards(cards)){
                    var route=(PointF[])projectRoute.Invoke(null,new object[]{card,cards});Need(route[route.Length-1]==new PointF(240,245),"Obstacle-aware project route still ends behind Violet "+count+"/"+card.GroupId);Need(OnBorder(route[0],card.Bounds),"Obstacle-aware project route begins at its own card border "+count+"/"+card.GroupId);Need(AvoidsCards(route,cards),"Project route avoids every foreign card and source strip "+count+"/"+card.GroupId+routeCollision);
                }
                foreach(string id in new[]{"local","msi"})Need(AvoidsCards((PointF[])hub.Invoke(null,new object[]{id}),cards),"Orange model association avoids the source strip and foreign cards "+count+"/"+id);
            }
        }
        private static bool OnBorder(PointF point,Rectangle bounds){return point.X>=bounds.Left-.01&&point.X<=bounds.Right+.01&&point.Y>=bounds.Top-.01&&point.Y<=bounds.Bottom+.01&&(Math.Abs(point.X-bounds.Left)<.01||Math.Abs(point.X-bounds.Right)<.01||Math.Abs(point.Y-bounds.Top)<.01||Math.Abs(point.Y-bounds.Bottom)<.01);}
        private static bool AvoidsCards(PointF[] route,List<Worker.WebCard> cards){routeCollision="";for(int segment=1;segment<route.Length;segment++)for(int sample=1;sample<200;sample++){float f=sample/200f;var point=new PointF(route[segment-1].X+(route[segment].X-route[segment-1].X)*f,route[segment-1].Y+(route[segment].Y-route[segment-1].Y)*f);foreach(var card in cards)if(point.X>card.Bounds.Left+.01&&point.X<card.Bounds.Right-.01&&point.Y>card.Bounds.Top+.01&&point.Y<card.Bounds.Bottom-.01){routeCollision="; enters "+card.Role+" "+card.GroupId+" "+card.Bounds+" at "+point;return false;}}return true;}
        private static Bitmap ResourceFrame(Dictionary<string,object> state,double time)
        {
            var image=new Bitmap(480,480,PixelFormat.Format24bppRgb);using(var worker=new Worker())using(var g=Graphics.FromImage(image)){g.Clear(Color.Black);g.SmoothingMode=SmoothingMode.AntiAlias;g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;var method=typeof(Worker).GetMethod("DrawWebResources",BindingFlags.Instance|BindingFlags.NonPublic);method.Invoke(worker,new object[]{g,state,time});}return image;
        }
        private static bool Pink(Color c){return c.R>100&&c.B>70&&c.G<c.R*.8;}
        private static int Filled(Bitmap image,int x,int y,int width){int count=0;for(int i=0;i<width;i++)if(Pink(image.GetPixel(x+i,y)))count++;return count;}
        private static Rectangle InkBounds(Bitmap image,Rectangle area,Func<Color,bool> ink){int left=area.Right,top=area.Bottom,right=area.Left-1,bottom=area.Top-1;for(int y=area.Top;y<area.Bottom;y++)for(int x=area.Left;x<area.Right;x++)if(ink(image.GetPixel(x,y))){left=Math.Min(left,x);top=Math.Min(top,y);right=Math.Max(right,x);bottom=Math.Max(bottom,y);}return right<left?Rectangle.Empty:Rectangle.FromLTRB(left,top,right+1,bottom+1);}
        private static bool OpaqueIntersects(Bitmap image,Rectangle area){for(int y=area.Top;y<area.Bottom;y++)for(int x=area.Left;x<area.Right;x++)if(image.GetPixel(x,y).A>128)return true;return false;}
        private static void TemperatureInkChecks()
        {
            var boundsMethod=typeof(Worker).GetMethod("WebTemperatureBounds",BindingFlags.Static|BindingFlags.NonPublic);var draw=typeof(Worker).GetMethod("DrawWebTemperature",BindingFlags.Instance|BindingFlags.NonPublic);Need(boundsMethod!=null&&draw!=null,"Temperature ink uses the renderer's actual column geometry");var host=new Rectangle(16,370,214,94);
            using(var labels=ResourceFrame(State(0,0,false),1.5))foreach(int column in new[]{0,1}){
                var columnBounds=(RectangleF)boundsMethod.Invoke(null,new object[]{host,column});var labelArea=new Rectangle(host.Left+(column==0?8:116),host.Top+17,80,16);var labelInk=InkBounds(labels,labelArea,Pink);var loadInk=InkBounds(labels,new Rectangle(host.Left+8,host.Top+63,65,14),Pink);Need(!labelInk.IsEmpty&&!loadInk.IsEmpty,"CPU/GPU and load labels have visible ink for column "+column);
                foreach(string value in new[]{"0°C","9°C","60°C","99°C","100°C","149°C","—"})using(var worker=new Worker())using(var image=new Bitmap(480,480,PixelFormat.Format24bppRgb)){
                    using(var g=Graphics.FromImage(image)){g.Clear(Color.Black);g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;draw.Invoke(worker,new object[]{g,value,columnBounds});}
                    var ink=InkBounds(image,new Rectangle(0,0,480,480),delegate(Color c){return c.R>160&&c.G>160&&c.B>160;});Need(!ink.IsEmpty,"Temperature glyphs are present: "+column+"/"+value);Need(ink.Bottom<loadInk.Top,"Temperature number and unit clear the GPU-load label/bar row: "+column+"/"+value);Need(ink.Left>=columnBounds.Left-1&&ink.Right<=columnBounds.Right+1,"Temperature and unit fit their own column: "+column+"/"+value);if(value!="—"){int gap=ink.Top-labelInk.Bottom;Need(gap>=0&&gap<=(value.StartsWith("100",StringComparison.Ordinal)||value.StartsWith("149",StringComparison.Ordinal)?10:4),"Temperature follows its CPU/GPU label without overlap or dead gap: "+column+"/"+value);}
                }
            }
        }
        private static void ResourceChecks(string directory)
        {
            var state=State(0,0,false);var resources=Values.Rows(Values.Obj(state["coolerDisplay"])["resources"]);var first=resources[0];var second=resources[1];
            foreach(int percent in new[]{0,1,37,67,100}){
                first["gpuLoad"]=Metric(percent);second["gpuLoad"]=Metric(100-percent);first["vramUsed"]=Metric(percent/100.0*16*1073741824);first["vramTotal"]=Metric(16.0*1073741824);
                using(var image=ResourceFrame(state,1.1)){
                    int gpu=Filled(image,94,440,92),vram=Filled(image,142,454,44),other=Filled(image,324,440,92);Need(Math.Abs(gpu-(int)Math.Round(92*percent/100.0))<=2,"GPU bar is proportional at "+percent+" percent");Need(Math.Abs(vram-(int)Math.Round(44*percent/100.0))<=2,"VRAM bar is proportional at "+percent+" percent");Need(Math.Abs(other-(int)Math.Round(92*(100-percent)/100.0))<=2,"MSI has an independent GPU load at "+(100-percent)+" percent");image.Save(Path.Combine(directory,"resource-bars-"+percent+".png"),ImageFormat.Png);
                }
            }
            first["gpuLoad"]=Metric(67);Values.Obj(first["gpuLoad"])["observedAt"]=When(-6);first["vramUsed"]=Metric(3.0*1073741824);Values.Obj(first["vramUsed"])["observedAt"]=When(-6);
            using(var image=ResourceFrame(state,1.1)){Need(Filled(image,94,440,92)==0,"Stale GPU reading leaves no misleading fill");Need(Filled(image,142,454,44)==0,"Stale VRAM reading leaves no misleading fill");}
            first["gpuLoad"]=Metric(null);first["vramTotal"]=Metric(0);using(var image=ResourceFrame(state,1.1)){Need(Filled(image,94,440,92)==0,"Missing GPU reading leaves no fill");Need(Filled(image,142,454,44)==0,"Zero VRAM capacity is unavailable rather than a full/empty percentage claim");}
            first["cpuTemperature"]=Metric(149);first["gpuTemperature"]=Metric(100);second["cpuTemperature"]=Metric(118);second["gpuTemperature"]=Metric(149);using(var image=ResourceFrame(state,1.1))image.Save(Path.Combine(directory,"three-digit-temperatures.png"),ImageFormat.Png);
            using(var a=ResourceFrame(State(0,0,false),.1))using(var b=ResourceFrame(State(0,0,false),1.5)){Need(Same(a,b,new Rectangle(16,390,444,74)),"Resource values, meters and dividers remain free of animated particles");Need(!Same(a,b,new Rectangle(16,372,214,17))&&!Same(a,b,new Rectangle(246,372,214,17)),"Both centered machine headings pulse independently of plain resource content");}
            using(var image=ResourceFrame(State(0,0,false),0))foreach(int x in new[]{16,246}){var ink=InkBounds(image,new Rectangle(x+5,371,204,17),delegate(Color c){return c.R>180&&c.G>180&&c.B>180;});Need(!ink.IsEmpty&&Math.Abs((ink.Left+ink.Right)/2.0-(x+107))<=2,"Machine heading is actually centered by native text ink: "+x);}
        }
        private static void ParticleChecks()
        {
            var particles=typeof(Worker).GetMethod("WebStatusParticles",BindingFlags.Instance|BindingFlags.NonPublic);var flash=typeof(Worker).GetMethod("WebFlash",BindingFlags.Static|BindingFlags.NonPublic);Need(particles!=null&&flash!=null,"Status animation can be checked through its actual native drawing path");
            foreach(string status in new[]{"working","reviewing","test_failed","waiting","finished","queued","loaded","idle"})using(var worker=new Worker()){
                worker.UpdateWebTraffic(Worker.BuildWebScene(State(3),Config(),.1),.1);var card=new Worker.WebCard{Bounds=new Rectangle(100,100,156,25),Role="CHAT",Body="CODEX CHAT",Label="Readable chat name",Status=status,ObservedAt=When()};var images=new List<Bitmap>();
                try{foreach(double time in new[]{.25,.75}){worker.UpdateWebTraffic(Worker.BuildWebScene(State(3),Config(),time),time);var image=new Bitmap(480,480,PixelFormat.Format24bppRgb);using(var g=Graphics.FromImage(image)){g.Clear(Color.Black);g.SmoothingMode=SmoothingMode.AntiAlias;particles.Invoke(worker,new object[]{g,card,time});}images.Add(image);}
                    bool visible=false,confined=true;var outer=card.Bounds;outer.Inflate(8,8);var inner=card.Bounds;inner.Inflate(-7,-7);foreach(var image in images)for(int y=0;y<480;y++)for(int x=0;x<480;x++){var c=image.GetPixel(x,y);if(c.R+c.G+c.B==0)continue;visible=true;if(!outer.Contains(x,y)||inner.Contains(x,y))confined=false;}
                    bool animated=status=="working"||status=="reviewing"||status=="test_failed"||status=="waiting"||status=="finished";Need(visible==animated,"Particles follow the observed status without animating inactive or queued cards: "+status);Need(confined,"Status particles remain confined to their web-item border: "+status);if(animated)Need(!Same(images[0],images[1],outer),"Status particles move along their actual border: "+status);
                    if(status=="test_failed"||status=="waiting"||status=="finished"){Color a=(Color)flash.Invoke(null,new object[]{status,.25}),b=(Color)flash.Invoke(null,new object[]{status,.75}),cycle=(Color)flash.Invoke(null,new object[]{status,1.25});Need(a.ToArgb()==cycle.ToArgb()&&a.ToArgb()!=b.ToArgb(),"Status brightness repeats on the approved one-second cycle: "+status);Need(status=="test_failed"?a.R>a.G&&a.R>a.B:status=="waiting"?a.R>a.B&&a.G>a.B:a.G>a.R&&a.G>a.B,"Status particles keep their approved failure/input/finished color: "+status);}
                }finally{foreach(var image in images)image.Dispose();}
            }
        }
        private static void NativePreviews(string directory,string atlas)
        {
            foreach(int count in new[]{0,1,2,3,6,7,12}){
                var state=State(count);var config=Config(atlas);using(var worker=new Worker())using(var image=worker.DrawFrame(state,config,1.1)){Need(image.Width==480&&image.Height==480,"Native preview is exactly 480 x 480 for "+count+" projects");image.Save(Path.Combine(directory,"native-"+count+"-projects.png"),ImageFormat.Png);}
                File.WriteAllText(Path.Combine(directory,"native-"+count+"-projects-state.json"),new JavaScriptSerializer().Serialize(Obj("synthetic",true,"snapshot",state,"settings",config)),new UTF8Encoding(false));
            }
            var missing=State(3);Values.Rows(Values.Obj(missing["coolerDisplay"])["resources"])[1].Clear();using(var worker=new Worker())using(var image=worker.DrawFrame(missing,Config(atlas),1.1))image.Save(Path.Combine(directory,"native-missing-msi.png"),ImageFormat.Png);
            var attention=State(6);Node(attention,"chat-0-1")["status"]="waiting";Node(attention,"chat-1-1")["status"]="test_failed";Node(attention,"chat-2-1")["status"]="turn_finished";Node(attention,"chat-2-1")["observedAt"]=When(-.5);using(var worker=new Worker())using(var image=worker.DrawFrame(attention,Config(atlas),1.1))image.Save(Path.Combine(directory,"native-mixed-states.png"),ImageFormat.Png);
            string frames=Path.Combine(directory,"animation-30fps");Directory.CreateDirectory(frames);var animation=State(6);Node(animation,"chat-0-1")["status"]="waiting";Node(animation,"chat-1-1")["status"]="test_failed";using(var worker=new Worker())for(int frame=0;frame<120;frame++){RefreshFixture(animation);using(var image=worker.DrawFrame(animation,Config(atlas),frame/30.0))image.Save(Path.Combine(frames,"frame-"+frame.ToString("000",CultureInfo.InvariantCulture)+".png"),ImageFormat.Png);}Need(Directory.GetFiles(frames,"frame-*.png").Length==120,"Four-second preview uses 120 actual native renderer frames at 30 FPS");
            foreach(string mode in new[]{"dashboard","live_mini"})using(var worker=new Worker()){var config=Config(atlas);config["mode"]=mode;config["captureEnabled"]=false;using(var image=worker.DrawFrame(State(3),config,1.1)){Need(image.Width==480&&image.Height==480,"Both Violet sources retain native frame geometry: "+mode);image.Save(Path.Combine(directory,"native-source-"+mode+".png"),ImageFormat.Png);}}
            using(var worker=new Worker()){var state=State(3);var deck=Config(atlas);deck["layout"]="command_deck";var legacy=new Dictionary<string,object>(deck);legacy.Remove("layout");using(var a=worker.DrawFrame(state,deck,1.1))using(var b=worker.DrawFrame(state,legacy,1.1)){Need(Same(a,b,new Rectangle(0,0,480,480)),"Missing layout remains byte-identical to Command Deck default");a.Save(Path.Combine(directory,"native-command-deck.png"),ImageFormat.Png);}}
        }
        private static void RenderTimings(string directory,string atlas)
        {
            var rows=new List<Dictionary<string,object>>();foreach(int count in new[]{3,6,12})using(var worker=new Worker()){
                var state=State(count);var config=Config(atlas);for(int warm=0;warm<4;warm++)using(var image=worker.DrawFrame(state,config,warm/30.0)){}
                var milliseconds=new List<double>();for(int frame=0;frame<30;frame++){RefreshFixture(state);var timer=Stopwatch.StartNew();using(var image=worker.DrawFrame(state,config,(frame+4)/30.0)){timer.Stop();milliseconds.Add(timer.Elapsed.TotalMilliseconds);}}
                double sum=0;foreach(double value in milliseconds)sum+=value;milliseconds.Sort();rows.Add(Obj("projectCount",count,"sampleFrames",milliseconds.Count,"warmupFrames",4,"meanMilliseconds",sum/milliseconds.Count,"p95Milliseconds",milliseconds[(int)Math.Ceiling(milliseconds.Count*.95)-1],"minMilliseconds",milliseconds[0],"maxMilliseconds",milliseconds[milliseconds.Count-1]));
            }
            File.WriteAllText(Path.Combine(directory,"native-render-timings.json"),new JavaScriptSerializer().Serialize(Obj("synthetic",true,"api","Worker.DrawFrame","pngEncodingIncluded",false,"jpegEncodingIncluded",false,"physicalDeliveryMeasured",false,"opticalFpsMeasured",false,"rows",rows)),new UTF8Encoding(false));
        }
        private static void ArtworkCompositionChecks(string directory)
        {
            using(var assets=VioletAnimationAssets.FromAssembly()){
                if(assets==null){File.WriteAllText(Path.Combine(directory,"artwork-composition.json"),new JavaScriptSerializer().Serialize(Obj("performed",false,"reason","Optional embedded animation resource was not supplied")),new UTF8Encoding(false));return;}
                var flags=BindingFlags.Static|BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public;var field=typeof(Worker).GetField("WebVioletBounds",flags);var property=typeof(Worker).GetProperty("WebVioletBounds",flags);Need(field!=null||property!=null,"Artwork composition uses the native renderer's actual Violet target");var target=(Rectangle)(field!=null?field.GetValue(null):property.GetValue(null,null));
                Rectangle regularFocus,denseFocus,sourceBounds;using(var layout=new Worker()){var scene=Worker.BuildWebScene(State(2),Config(),1);var cards=layout.LayoutWeb(scene,1);regularFocus=cards.Find(delegate(Worker.WebCard card){return card.Role=="FOCUS";}).Bounds;sourceBounds=cards.Find(delegate(Worker.WebCard card){return card.Role=="SOURCE";}).Bounds;}using(var layout=new Worker()){var scene=Worker.BuildWebScene(State(12),Config(),1);denseFocus=layout.LayoutWeb(scene,1).Find(delegate(Worker.WebCard card){return card.Role=="FOCUS";}).Bounds;}
                var sequences=(IDictionary)typeof(VioletAnimationAssets).GetField("sequences",flags).GetValue(assets);var at=typeof(VioletAnimationAssets).GetMethod("At",flags);var transform=typeof(VioletAnimationAssets).GetMethod("Transform",flags);var rows=new List<Dictionary<string,object>>();var failures=new List<string>();Action<bool,string> artCheck=delegate(bool ok,string label){if(ok)Checks.Add(label);else failures.Add(label);};var ids=new List<string>(VioletAnimationAssets.Specifications.Keys);ids.Sort(StringComparer.Ordinal);string artDirectory=Path.Combine(directory,"artwork-composition");Directory.CreateDirectory(artDirectory);
                using(var contact=new Bitmap(960,960,PixelFormat.Format24bppRgb))using(var cg=Graphics.FromImage(contact)){
                    cg.Clear(Color.Black);int index=0;foreach(string id in ids){
                        int count=assets.FrameCount(id);for(int frame=0;frame<count;frame++)using(var transparent=new Bitmap(480,480,PixelFormat.Format32bppArgb)){
                            using(var g=Graphics.FromImage(transparent)){g.Clear(Color.Transparent);assets.Draw(g,id,frame,target);}
                            Rectangle scan=target;scan.Inflate(20,20);scan.Intersect(new Rectangle(0,0,480,480));var ink=InkBounds(transparent,scan,delegate(Color c){return c.A>20&&(c.R>20||c.G>20||c.B>20);});artCheck(!ink.IsEmpty&&ink.Width>=90&&ink.Height>=106,"Original Violet retains the approved final composition size: "+id+"/"+frame+" "+ink);
                            object pose=at.Invoke(null,new object[]{sequences[id],assets.FrameIndex(id,frame)});var key=(VioletAnimationAssets.Key)pose.GetType().GetField("Key",flags).GetValue(pose);var tape=new List<PointF>();foreach(double along in new[]{-key.Width/2,key.Width/2})foreach(double across in new[]{-10.0,10.0}){double sx=key.X+Math.Cos(key.Angle)*along-Math.Sin(key.Angle)*across,sy=key.Y+Math.Sin(key.Angle)*along+Math.Cos(key.Angle)*across;tape.Add((PointF)transform.Invoke(null,new object[]{pose,sx,sy,target}));}
                            float minX=480,minY=480,maxX=0,maxY=0;foreach(var point in tape){minX=Math.Min(minX,point.X);minY=Math.Min(minY,point.Y);maxX=Math.Max(maxX,point.X);maxY=Math.Max(maxY,point.Y);}var tapeBounds=RectangleF.FromLTRB(minX,minY,maxX,maxY);
                            bool regularOverlap=OpaqueIntersects(transparent,regularFocus),denseOverlap=OpaqueIntersects(transparent,denseFocus),sourceOverlap=OpaqueIntersects(transparent,sourceBounds),anchorOpaque=true;for(int y=-6;y<=6;y++)for(int x=-6;x<=6;x++)if(transparent.GetPixel(240+x,245+y).A<240)anchorOpaque=false;
                            if(sourceOverlap||regularOverlap||denseOverlap)transparent.Save(Path.Combine(artDirectory,"overlap-"+id+"-"+frame+".png"),ImageFormat.Png);
                            artCheck(!regularOverlap&&!denseOverlap,"All opaque original artwork clears both actual focus densities: "+id+"/"+frame);artCheck(!sourceOverlap,"All opaque original artwork clears the actual source strip: "+id+"/"+frame);artCheck(anchorOpaque,"Original artwork fully hides the attachment particle endpoint: "+id+"/"+frame);
                            artCheck(!tapeBounds.IntersectsWith(regularFocus)&&!tapeBounds.IntersectsWith(denseFocus),"REDACTED tape clears both focus-panel densities: "+id+"/"+frame);artCheck(!tapeBounds.IntersectsWith(sourceBounds),"REDACTED tape clears the source strip: "+id+"/"+frame+" "+tapeBounds);artCheck(tapeBounds.Bottom<322,"REDACTED tape clears model cards: "+id+"/"+frame);
                            rows.Add(Obj("animation",id,"frame",frame,"target",new[]{target.X,target.Y,target.Width,target.Height},"visibleInk",new[]{ink.X,ink.Y,ink.Width,ink.Height},"tapeBounds",new[]{tapeBounds.X,tapeBounds.Y,tapeBounds.Width,tapeBounds.Height},"bodyIntersectsSourceStrip",sourceOverlap,"bodyIntersectsRegularFocus",regularOverlap,"bodyIntersectsDenseFocus",denseOverlap,"anchorDiskOpaque",anchorOpaque));
                            if(frame==count/2)using(var image=new Bitmap(480,480,PixelFormat.Format24bppRgb))using(var g=Graphics.FromImage(image))using(var font=new Font("Segoe UI",12,FontStyle.Regular,GraphicsUnit.Pixel)){
                                g.Clear(Color.Black);g.DrawImageUnscaled(transparent,0,0);using(var pen=new Pen(Color.FromArgb(70,70,70),1)){g.DrawRectangle(pen,denseFocus);g.DrawRectangle(pen,sourceBounds);g.DrawRectangle(pen,16,322,214,36);g.DrawRectangle(pen,246,322,214,36);}g.DrawString("COMPOSITION GUIDES · "+id,font,Brushes.White,8,14);image.Save(Path.Combine(artDirectory,id+".png"),ImageFormat.Png);cg.DrawImage(image,new Rectangle(index%4*240,index/4*240,240,240));
                            }
                        }index++;
                    }contact.Save(Path.Combine(directory,"native-fourteen-pose-composition.png"),ImageFormat.Png);
                }
                File.WriteAllText(Path.Combine(directory,"artwork-composition.json"),new JavaScriptSerializer{MaxJsonLength=1048576}.Serialize(Obj("performed",true,"synthetic",true,"nativeCompositor",true,"originalResourceUnchanged",true,"animationCount",ids.Count,"regularFocus",regularFocus.ToString(),"denseFocus",denseFocus.ToString(),"sourceBounds",sourceBounds.ToString(),"sampledPoses",rows,"failures",failures,"guideImagesAreNotApplicationScreens",true)),new UTF8Encoding(false));Need(failures.Count==0,"All original-art composition frames clear panel text and retain approved visible size; "+failures.Count+" failures"+(failures.Count>0?"; first="+failures[0]:""));
            }
        }
        private static void VioletSourceBoundsChecks()
        {
            var dashboard=Worker.WebVioletTarget(Config());var mini=Config();mini["mode"]="live_mini";var captured=Worker.WebVioletTarget(mini);Need(dashboard==Worker.WebVioletBounds,"Dashboard composition uses its reviewed original-art stage");Need(captured==new Rectangle(178,165,124,134),"Opaque live-mini capture uses a distinct bounded image rectangle");Need(!captured.IntersectsWith(new Rectangle(182,57,116,105))&&!captured.IntersectsWith(new Rectangle(174,300,132,18)),"Opaque mini capture cannot cover focused text or the source strip");
        }
        [STAThread] private static int Main(string[] args)
        {
            Console.OutputEncoding=new UTF8Encoding(false);try{if(args.Length<1||args.Length>3||args.Length==3&&args[2]!="timing")throw new ArgumentException("Pass an absent isolated output directory, optional approved atlas and optional timing-only scope.");string directory=Path.GetFullPath(args[0]),atlas=args.Length>=2?Path.GetFullPath(args[1]):null;if(Directory.Exists(directory)||File.Exists(directory))throw new IOException("Use an absent fixture directory.");Directory.CreateDirectory(directory);if(args.Length==3){RenderTimings(directory,atlas);return 0;}
                SceneChecks();ChildDetailChecks();CompletionBoundaryChecks();WorkloadChecks();ResourceChecks(directory);TemperatureInkChecks();ParticleChecks();VioletSourceBoundsChecks();NativePreviews(directory,atlas);RenderTimings(directory,atlas);RouteChecks();ArtworkCompositionChecks(directory);
                var report=Obj("ok",true,"checks",Checks,"synthetic",true,"nativeResolution",new[]{480,480},"installedStateChanged",false,"hardwareTested",false,"inferenceRequested",false,"sensorRequested",false,"usbRequested",false);string json=new JavaScriptSerializer().Serialize(report);File.WriteAllText(Path.Combine(directory,"violet-web-polish-report.json"),json,new UTF8Encoding(false));Console.WriteLine(json);return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
