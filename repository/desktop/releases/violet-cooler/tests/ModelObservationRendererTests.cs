// Isolated native tests. No worker service, inference, sensors or cooler transport.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;

namespace InterlinkedMaster
{
    static class ModelObservationRendererTests
    {
        static int checks;
        static string When(double seconds=0) { return DateTime.UtcNow.AddSeconds(seconds).ToString("o"); }
        static Dictionary<string,object> Obj(params object[] pairs) {
            var result=new Dictionary<string,object>();
            for(int i=0;i<pairs.Length;i+=2)result.Add((string)pairs[i],pairs[i+1]);
            return result;
        }
        static Dictionary<string,object> Host(string id) {
            return Obj("id",id,"modelObservationVersion",1,"observedAt",When(),"residencyStatus","fresh",
                "loadedModels",new object[0],"additionalLoadedCount",0,"requestStatus","observed",
                "requestCoverage","interlinked-node","modelRequests",new object[0]);
        }
        static Dictionary<string,object> Model(string name,string digest) { return Obj("id",name,"digest",digest); }
        static Dictionary<string,object> Request(string name,string digest,string phase) {
            return Obj("modelId",name,"digest",digest,"phase",phase);
        }
        static Dictionary<string,object> State(params Dictionary<string,object>[] hosts) {
            return Obj("utc",When(),"ai",Obj("available",true,"observedAt",When(),"hosts",hosts));
        }
        static Worker.WebCard Card(Dictionary<string,object> state,string id="local",double time=0) {
            var cards=Worker.ModelHostCards(state,time);
            if(cards.Count!=2)throw new Exception("Expected two simultaneous cards");
            return cards.Find(row=>row.Host==id);
        }
        static void Check(bool ok,string report) {
            if(!ok)throw new Exception(report);
            checks++;
        }
        static bool SamePixels(Bitmap a,Bitmap b,Rectangle rect) {
            for(int y=rect.Top;y<rect.Bottom;y++)for(int x=rect.Left;x<rect.Right;x++)
                if(a.GetPixel(x,y).ToArgb()!=b.GetPixel(x,y).ToArgb())return false;
            return true;
        }
        static void StatusChecks() {
            var local=Host("local");var msi=Host("msi");var state=State(local,msi);
            var ai=Values.Obj(state["ai"]);
            Check(Card(state).Body=="NO MODELS LOADED"&&Card(state).Summary=="NO NODE CALL","Fresh complete empty observation");
            local["loadedModels"]=new[]{Model("same:q2","sha-A")};
            msi["loadedModels"]=new[]{Model("same:q2","sha-A")};
            foreach(var phase in new[]{"queued","in_flight","running"}){
                msi["modelRequests"]=new[]{Request("same:q2","sha-A",phase)};
                var remote=Card(state,"msi");
                Check(remote.NodeId=="model:msi:sha-A"&&remote.Body=="LOADED","MSI identity and residency "+phase);
                Check(remote.Summary==(phase=="queued"?"QUEUED":phase=="in_flight"?"IN FLIGHT":"RUNNING"),"MSI activity "+phase);
                Check((remote.Status=="working")== (phase=="running"),"Only positive running evidence animates");
                Check(Card(state).Summary=="NO NODE CALL"&&Card(state).NodeId=="model:local:sha-A","Independent local digest");
            }
            local["modelRequests"]=new[]{Request("same:q2","sha-A","running")};
            Check(Card(state).HostRunning==1&&Card(state,"msi").HostRunning==1,"Simultaneous running");
            msi["modelRequests"]=new object[0];msi["loadedModels"]=new object[0];
            Check(Card(state,"msi").Body=="NO MODELS LOADED"&&Card(state,"msi").Summary=="NO NODE CALL","Completion and unload clear previous identity");
            msi["residencyStatus"]="unavailable";msi["modelRequests"]=new[]{Request("other:4b","sha-B","in_flight")};
            Check(Card(state,"msi").Body=="RESIDENCY UNKNOWN"&&Card(state,"msi").Summary=="IN FLIGHT","Activity survives independent residency outage");
            msi["observedAt"]=When(-6);
            Check(Card(state,"msi").Summary=="ACTIVITY UNKNOWN"&&Card(state).Summary=="RUNNING","Only stale host expires");
            msi["observedAt"]=When(30);
            Check(Card(state,"msi").Label=="","Future observations cannot claim residency or activity");
            local["modelRequests"]=new[]{Request("same:q2","sha-A","running"),Request("same:q2","sha-A","in_flight"),Request("same:q2","sha-A","queued")};
            Check(Card(state).Summary=="RUN 1 · SENT 1 · Q 1","Overlapping phases preserved");
            local["loadedModels"]=new[]{Model("same:q2","sha-A"),Model("same:q2","sha-B")};
            Check(Card(state,"local",4).NodeId=="model:local:sha-B"&&Card(state,"local",4).HostRunning==1,"Rotate retagged identities and retain host running count");
            local["loadedModels"]=new[]{Model("same:q2","sha-A")};
            local["modelRequests"]=new[]{Request("same:q2","","queued")};
            Check(Card(state).ItemCount==1&&Card(state).Summary=="QUEUED","Digestless queue matches unambiguous host tag");
            local["additionalLoadedCount"]=2;local["loadedModels"]=new object[0];
            Check(Card(state).Body=="RESIDENCY UNKNOWN"&&Card(state).HiddenCount==2,"Truncated inventory cannot prove absent");
            local["additionalLoadedCount"]=0;
            Check(Card(state).Body=="UNLOADED"&&Card(state).Summary=="QUEUED","Known absent while queued");
            local["modelRequests"]=new[]{Request("same:q2","sha-A","running")};
            Check(Card(state).Body=="RESIDENCY UNKNOWN"&&Card(state).Summary=="RUNNING"&&Card(state).HostRunning==1,"First evaluation after an empty inventory waits for residency corroboration");
            local["loadedModels"]=new[]{Model("same:q2","sha-A")};
            Check(Card(state).Body=="LOADED"&&Card(state).Summary=="RUNNING","Next inventory corroborates active model residency");
            local["loadedModels"]=new object[]{"bad row"};local["modelRequests"]=new[]{Request("same:q2","","unexpected")};
            Check(Card(state).Body=="RESIDENCY UNKNOWN"&&Card(state).Summary=="ACTIVITY UNKNOWN","Malformed lists are unknown");
            local["loadedModels"]=new object[0];local.Remove("additionalLoadedCount");
            Check(Card(state).Body=="RESIDENCY UNKNOWN","Unspecified inventory completeness");
            local["additionalLoadedCount"]=0;local["modelRequests"]=new[]{Request("injected","x","running")};local["requestCoverage"]="other";
            Check(Card(state).Summary=="ACTIVITY UNKNOWN","Unsupported coverage cannot prove execution");
            local.Remove("modelObservationVersion");
            Check(Card(state).Body=="RESIDENCY UNKNOWN"&&Card(state).Summary=="ACTIVITY UNKNOWN","Legacy inventories and activity are unverified");
            state=State(Host("local"));ai=Values.Obj(state["ai"]);
            Check(Card(state,"msi").Body=="RESIDENCY UNKNOWN","Missing host renders unknown");
            ai["observedAt"]=When(-16);
            Check(Card(state).Summary=="ACTIVITY UNKNOWN","Expired parent AI observation");
            ai["observedAt"]=When();state["utc"]=When(-16);
            Check(Card(state).Body=="RESIDENCY UNKNOWN","Expired outer snapshot");
        }
        static void CoordinatorChecks() {
            var host=Host("msi");host["requestStatus"]="unavailable";
            var state=State(Host("local"),host);var ai=Values.Obj(state["ai"]);
            var selection=Obj("host","msi","modelId","selected:4b","digest","sha");
            var flow=Obj("id","flow","phase","working","phaseAt",When(),"observedAt",When(),"workerId","worker","worker",selection,"reviewer",selection);
            ai["flows"]=new[]{flow};
            foreach(string phase in new[]{"preparing","working","applying","reviewing","review_pending"}){
                flow["phase"]=phase;var card=Card(state,"msi");
                Check(card.Label==""&&card.Status=="idle"&&card.Summary=="ACTIVITY UNKNOWN","Workflow alone must not indicate execution: "+phase);
            }
            flow["phase"]="working";
            var call=Obj("id","call","host","msi","modelId","selected:4b","digest","sha","flowId","flow","phase","queued","phaseAt",When());
            ai["activeCalls"]=new[]{call};
            Check(Card(state,"msi").Summary=="APP QUEUED · NODE ?"&&Card(state).Summary=="NO NODE CALL","Coordinator queue is scoped and labelled");
            call["phase"]="request_pending";
            Check(Card(state,"msi").Summary=="APP SENT · NODE ?"&&Card(state,"msi").Status=="idle","Coordinator dispatch is distinct from execution");
            flow["observedAt"]=When(-181);
            Check(Card(state,"msi").Summary=="ACTIVITY UNKNOWN","Expired owner cannot sustain fallback");
            flow["observedAt"]=When();call["stale"]=true;
            Check(Card(state,"msi").Summary=="ACTIVITY UNKNOWN","Explicit stale call is rejected");
            call["stale"]=false;call["flowId"]="orphan";
            Check(Card(state,"msi").Summary=="ACTIVITY UNKNOWN","Orphan call is rejected");
            call["flowId"]="flow";call["phase"]="running";
            Check(Card(state,"msi").Summary=="ACTIVITY UNKNOWN","Legacy coordinator running phase cannot prove runtime progress");
            call["phase"]="request_pending";host["requestStatus"]="observed";
            Check(Card(state,"msi").Summary=="NO NODE CALL","Fresh node observations own execution state");
            host.Remove("modelObservationVersion");host["available"]=true;host["stale"]=false;
            Check(Card(state,"msi").Summary=="APP SENT · NODE ?"&&Card(state,"msi").Body=="RESIDENCY UNKNOWN","Reachable legacy host reports only coordinator dispatch");
        }
        static void HistoryChecks() {
            var msi=Host("msi");var state=State(Host("local"),msi);
            msi["residencyStatus"]="unavailable";msi["requestStatus"]="unavailable";msi["observedAt"]=When(-12);
            msi["lastResidencyAt"]=When(-12);msi["lastLoadedModels"]=new[]{Model("prev:4b","old")};msi["lastAdditionalLoadedCount"]=1;
            var prior=Card(state,"msi");
            Check(prior.Body=="WAS LOADED 12s AGO"&&prior.Status=="idle"&&prior.Label=="prev:4b"&&prior.HiddenCount==1,"Dated last-seen MSI occupancy");
            msi["lastLoadedModels"]=new object[0];msi["lastAdditionalLoadedCount"]=0;
            Check(Card(state,"msi").Body=="WAS EMPTY 12s AGO"&&Card(state,"msi").Summary=="ACTIVITY UNKNOWN","Previous empty sample separate from current unknown");
            msi["lastResidencyAt"]=When(-31);
            Check(Card(state,"msi").Body=="RESIDENCY UNKNOWN","Last-seen expiry");
            msi["lastResidencyAt"]=When(60);
            Check(Card(state,"msi").Body=="RESIDENCY UNKNOWN","Future history is rejected");
            msi["lastResidencyAt"]=When(-12);msi["lastLoadedModels"]=new[]{Model("prev:4b","old")};
            msi["requestStatus"]="observed";msi["residencyStatus"]="fresh";msi["observedAt"]=When();
            Check(Card(state,"msi").Body=="NO MODELS LOADED"&&Card(state,"msi").Label=="","New inventory supersedes history immediately");
            msi["residencyStatus"]="unavailable";state["utc"]=When(-16);
            Check(Card(state,"msi").Label==""&&Card(state,"msi").Body=="RESIDENCY UNKNOWN","Stale snapshot suppresses legacy history");
            state["utc"]=When();msi.Remove("lastResidencyAt");
            Check(Card(state,"msi").Body=="RESIDENCY UNKNOWN","Explicit reset or failure clears last seen");
        }
        static void LayoutChecks(string output) {
            foreach(var layout in new[]{"command_deck","violet_web","violet_focus"}){
                var local=Host("local");var msi=Host("msi");var state=State(local,msi);
                var config=Obj("layout",layout,"mode","dashboard");
                var area=layout=="command_deck"?new Rectangle(23,32,136,54):layout=="violet_web"?new Rectangle(16,322,214,36):new Rectangle(18,106,122,56);
                var remote=layout=="command_deck"?new Rectangle(23,88,136,54):layout=="violet_web"?new Rectangle(246,322,214,36):new Rectangle(340,106,122,56);
                using(var worker=new Worker())using(var baseline=worker.DrawFrame(state,config,1)){
                    local["loadedModels"]=new[]{Model("alpha:4b","a")};local["modelRequests"]=new[]{Request("alpha:4b","a","in_flight")};
                    using(var inflight=worker.DrawFrame(state,config,1)){
                        Check(!SamePixels(baseline,inflight,area)&&SamePixels(baseline,inflight,remote),layout+" independent positive local drawing");
                        msi["residencyStatus"]="unavailable";msi["requestStatus"]="unavailable";
                        using(var unknown=worker.DrawFrame(state,config,1)){
                            Check(!SamePixels(inflight,unknown,remote)&&SamePixels(inflight,unknown,area),layout+" empty and disconnected MSI drawing");
                            local["modelRequests"]=new[]{Request("alpha:4b","a","running")};
                            using(var running=worker.DrawFrame(state,config,1)){
                                Check(!SamePixels(unknown,running,area),layout+" sent and running differ visibly");
                                if(output!=null)running.Save(Path.Combine(output,layout+".png"),System.Drawing.Imaging.ImageFormat.Png);
                            }
                        }
                    }
                }
                local["loadedModels"]=new[]{Model("a:4b","a"),Model("b:4b","b"),Model("c:4b","c")};
                using(var worker=new Worker()){
                    foreach(double time in new[]{4.0,8.0}){
                        local["modelRequests"]=new object[0];
                        using(var idle=worker.DrawFrame(state,config,time)){
                            local["modelRequests"]=new[]{Request("a:4b","a","running")};
                            var other=Card(state,"local",time);
                            Check(other.NodeId!="model:local:a"&&other.HostRunning==1&&other.Summary=="NO NODE CALL",
                                layout+" retains host total when another resident is on screen at "+time+"s");
                            using(var active=worker.DrawFrame(state,config,time))
                                Check(!SamePixels(idle,active,new Rectangle(area.Left,area.Top,area.Width,13)),
                                    layout+" keeps running count visible on host heading at "+time+"s");
                        }
                    }
                }
            }
            Check(Worker.WebAnimationTitle("new_listening")=="Listening","Captioned release retained");
        }
        // Compare against an unclipped complete line. In particular the bottom of Q
        // distinguishes QUEUED from OUEUED in the small LCD font.
        static void DetailInkChecks() {
            var draw=typeof(Worker).GetMethod("DrawWebModelDetail",
                System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
            using(var worker=new Worker())
            using(var normal=new Font("Segoe UI",11,FontStyle.Regular,GraphicsUnit.Pixel))
            using(var compact=new Font("Segoe UI",10,FontStyle.Regular,GraphicsUnit.Pixel))
            using(var brush=new SolidBrush(Color.FromArgb(250,245,255)))
            using(var format=(StringFormat)StringFormat.GenericTypographic.Clone()) {
                format.FormatFlags|=StringFormatFlags.NoWrap;
                var cases=new[] {
                    new[]{"WAS LOADED 12s AGO · ACTIVITY UNKNOWN","LOADED 12s AGO · ACTIVITY UNKNOWN"},
                    new[]{"WAS EMPTY 29s AGO · ACTIVITY UNKNOWN","EMPTY 29s AGO · ACTIVITY UNKNOWN"},
                    new[]{"WAS LOADED 29s AGO · SENT + QUEUED · NODE ?","LOADED 29s AGO · SENT + QUEUED · NODE ?"},
                    new[]{"RESIDENCY UNKNOWN · RUN 64 · SENT 64 · Q 64","RESIDENCY UNKNOWN · RUN 64 · SENT 64 · Q 64"},
                    new[]{"LOADED · RUN 1 · SENT 2 · Q 1","LOADED · RUN 1 · SENT 2 · Q 1"},
                    new[]{"NO NODE CALL","NO NODE CALL"}
                };
                foreach(var sample in cases)
                using(var actual=new Bitmap(220,24))
                using(var expected=new Bitmap(220,24))
                using(var native=Graphics.FromImage(actual))
                using(var reference=Graphics.FromImage(expected)) {
                    native.Clear(Color.Black); reference.Clear(Color.Black);
                    native.TextRenderingHint=reference.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                    var bounds=new RectangleF(6,3,202,13);
                    draw.Invoke(worker,new object[]{native,sample[0],bounds});
                    Font font=reference.MeasureString(sample[1],normal,1000,format).Width<=200 ? normal : compact;
                    float width=reference.MeasureString(sample[1],font,1000,format).Width;
                    reference.TranslateTransform(bounds.Left+1,bounds.Top);
                    if(width>200)reference.ScaleTransform(200/width,1);
                    reference.DrawString(sample[1],font,brush,PointF.Empty,format);
                    Check(SamePixels(expected,actual,new Rectangle(0,0,220,24)),"Unclipped Web qualifier: "+sample[0]);
                }
            }
        }

        [STAThread] static int Main(string[] args) {
            try {
                string output=args.Length>0?args[0]:null;
                StatusChecks();CoordinatorChecks();HistoryChecks();LayoutChecks(output);DetailInkChecks();
                Console.WriteLine("PASS "+checks+" synthetic renderer checks (3 layouts, 480x480, no service, inference or USB)");return 0;
            } catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
