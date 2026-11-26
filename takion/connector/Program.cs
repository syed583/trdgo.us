using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Globalization;

class Connector {
    static Settings cfg;
    static string Http(string method,string path,object value) {
        var request=(HttpWebRequest)WebRequest.Create("https://localhost:18443"+path);
        request.Method=method; request.Proxy=null; request.AllowAutoRedirect=false; request.Timeout=8000;
        request.ServicePoint.Expect100Continue=false;
        request.Headers["Authorization"]="Bearer "+cfg.token;
        request.ServerCertificateValidationCallback=(sender,cert,chain,errors)=> {
            if(cert==null || (errors & SslPolicyErrors.RemoteCertificateNameMismatch)!=0) return false;
            var certificate=new System.Security.Cryptography.X509Certificates.X509Certificate2(cert);
            if(DateTime.Now<certificate.NotBefore || DateTime.Now>certificate.NotAfter) return false;
            using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(cert.GetRawCertData())).Replace("-", "").ToLowerInvariant()==cfg.certificateSha256;
        };
        if(value!=null) {
            byte[] data=Encoding.UTF8.GetBytes(Shared.Json.Serialize(value)); request.ContentType="application/json"; request.ContentLength=data.Length;
            using(var stream=request.GetRequestStream()) stream.Write(data,0,data.Length);
        }
        using(var response=request.GetResponse()) using(var reader=new StreamReader(response.GetResponseStream())) return reader.ReadToEnd();
    }
    static string Bridge(string command) {
        using(var client=new TcpClient()) {
            var pending=client.BeginConnect(IPAddress.Loopback,17891,null,null);
            if(!pending.AsyncWaitHandle.WaitOne(3000)) throw new IOException("Bridge connection timed out");
            client.EndConnect(pending); client.ReceiveTimeout=7000; client.SendTimeout=3000;
            var stream=client.GetStream(); byte[] bytes=Encoding.ASCII.GetBytes(cfg.bridgeToken+"|"+command+"\n"); stream.Write(bytes,0,bytes.Length);
            var result=new StringBuilder(); int next;
            while((next=stream.ReadByte())>=0 && next!=10) { if(result.Length>=2048) throw new IOException("Oversize bridge response"); result.Append((char)next); }
            if(next<0) throw new IOException("Incomplete bridge response");
            return result.ToString();
        }
    }
    static int Main(string[] args) {
        try {
            bool created;
            using(var mutex=new Mutex(true,"Local\\TradeGoTakionConnectorPhase1",out created)) {
                if(!created) throw new Exception("Connector already running");
                cfg=Shared.Load(); ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
                bool execute=args.Length==1 && (args[0]=="--execute-demo-one-share" || args[0]=="--execute-demo-limit" );
                if(execute && ((args[0]=="--execute-demo-one-share" && Shared.Profile(cfg)!="MARKET_DAY") || (args[0]=="--execute-demo-limit" && Shared.Profile(cfg)!="LIMIT_EXTENDED"))) throw new Exception("Execution flag does not match configured profile");
                if(!execute) { Shared.Log("Read-only bridge check: "+Bridge("STATUS")); Shared.Log(Bridge("POSITION")); for(int i=0;i<5;i++) { Shared.Log(Bridge("QUOTE")); Thread.Sleep(1000); } return 0; }
                string stateDirectory=Path.Combine(Shared.Root,"connector",Shared.Profile(cfg)=="LIMIT_EXTENDED" ? "state-limit-extended" : "state");
                string path=Path.Combine(stateDirectory,"intent.json");
                Signal intent=File.Exists(path)?Shared.Read<Signal>(path):null;
                Shared.Log("Demo connector active. Maximum ONE BUY "+(Shared.Profile(cfg)=="LIMIT_EXTENDED" ? "limit/extended" : "market/day")+" order, "+Shared.Quantity(cfg)+" share(s). Ctrl+C stops polling.");
                for(;;) {
                    try {
                        if(intent==null) {
                            Signal next=Shared.Json.Deserialize<Signal>(Http("GET","/signals",null));
                            if(next==null) { Thread.Sleep(2000); continue; }
                            Shared.Validate(next,cfg);
                            if(DateTime.Parse(next.expiresUtc,CultureInfo.InvariantCulture,DateTimeStyles.RoundtripKind).ToUniversalTime()<=DateTime.UtcNow) throw new Exception("Signal expired; stopped");
                            Shared.WriteNew(path,next); intent=next;
                        }
                        Shared.Validate(intent,cfg);
                        // Always query before any submission, including after a connection loss.
                        string state=Bridge("STATUS");
                        string sent=Path.Combine(stateDirectory,"submission-attempt.json");
                        if(Shared.ShouldSubmit(state,File.Exists(sent))) {
                            if(DateTime.Parse(intent.expiresUtc,CultureInfo.InvariantCulture,DateTimeStyles.RoundtripKind).ToUniversalTime()<=DateTime.UtcNow) throw new Exception("Signal expired; no submission");
                            Shared.WriteNew(sent,intent);
                            state=Bridge("ORDER|"+intent.key+"|"+intent.symbol);
                        }
                        if(state=="NOT_READY") { Shared.Log("Waiting for configured simulation account"); Thread.Sleep(2000); continue; }
                        string[] f=state.Split('|');
                        if(f.Length!=8 || f[0]!=intent.key || f[1]!=intent.symbol) throw new Exception((state.StartsWith("ERROR|") ? "Bridge refused: "+state : "Bridge returned unmatched state")+"; stopped");
                        Shared.Log("Order "+intent.key+": "+f[2]);
                        Shared.Log(Bridge("POSITION"));
                        if(f[2]=="FILLED") {
                            var fill=new Fill {key=f[0],symbol=f[1],clientId=f[3],executionId=f[4],quantity=int.Parse(f[5]),price=decimal.Parse(f[6],CultureInfo.InvariantCulture),position=int.Parse(f[7])};
                            Shared.ValidateFill(fill,intent);
                            string fillPath=Path.Combine(stateDirectory,"fill.json");
                            if(!File.Exists(fillPath)) Shared.WriteNew(fillPath,fill);
                            Http("POST","/fills",fill); Shared.Log("Fill acknowledged by local stub. Connector finished."); return 0;
                        }
                        if(f[2]=="RECONCILE" || f[2]=="REJECTED") throw new Exception("Order requires manual review; no automatic resubmission");
                    } catch(WebException) { Shared.Log("HTTPS unavailable; retrying report/poll with the same key"); }
                      catch(IOException) { Shared.Log("Bridge/storage unavailable; retrying STATUS only before any decision"); }
                    Thread.Sleep(2000);
                }
            }
        } catch(Exception e) { Shared.Log("STOP: "+e.Message); return 1; }
    }
}
