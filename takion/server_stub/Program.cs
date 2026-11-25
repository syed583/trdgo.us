using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Threading;
using System.Collections.Generic;

class Stub {
    static Settings cfg;
    static string stateDir;
    static string ReadLine(Stream stream) {
        var b=new StringBuilder(); int ch;
        while((ch=stream.ReadByte())>=0) { if(ch==10) return b.ToString().TrimEnd('\r'); if(b.Length>=8192) throw new IOException("Line too long"); b.Append((char)ch); }
        throw new IOException("Unexpected EOF");
    }
    static string AcceptFill(Fill fill,Signal signal,string path) {
        Shared.ValidateFill(fill,signal);
        if(File.Exists(path)) {
            if(Shared.Json.Serialize(Shared.Read<Fill>(path))!=Shared.Json.Serialize(fill)) throw new Exception("Conflicting duplicate fill");
            return "{\"ok\":true,\"duplicate\":true}";
        }
        Shared.WriteNew(path,fill); return "{\"ok\":true,\"duplicate\":false}";
    }
    static void Handle(SslStream stream) {
        string[] request=ReadLine(stream).Split(' ');
        var headers=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase); string line; int total=0;
        while((line=ReadLine(stream))!="") { total+=line.Length; if(total>16384) throw new IOException("Headers too large"); int split=line.IndexOf(':'); if(split<1) throw new IOException("Invalid header"); headers.Add(line.Substring(0,split),line.Substring(split+1).Trim()); }
        string auth; int code=200; string body;
        if(!headers.TryGetValue("Authorization",out auth) || auth!="Bearer "+cfg.token) { code=401; body="{}"; }
        else if(request.Length!=3) { code=400; body="{}"; }
        else if(request[0]=="GET" && request[1]=="/signals") {
            string signalPath=Path.Combine(stateDir,"signal.json");
            body=File.Exists(signalPath)&&!File.Exists(Path.Combine(stateDir,"fill.json"))?File.ReadAllText(signalPath):"null";
        } else if(request[0]=="POST" && request[1]=="/fills") {
            string lengthText; int length;
            if(headers.ContainsKey("Transfer-Encoding") || !headers.TryGetValue("Content-Length",out lengthText) || !int.TryParse(lengthText,out length) || length<1 || length>8192) throw new IOException("Invalid body size");
            byte[] data=new byte[length]; int offset=0;
            while(offset<length) { int read=stream.Read(data,offset,length-offset); if(read==0) throw new IOException("Truncated body"); offset+=read; }
            try {
                body=AcceptFill(Shared.Json.Deserialize<Fill>(Encoding.UTF8.GetString(data)),Shared.Read<Signal>(Path.Combine(stateDir,"signal.json")),Path.Combine(stateDir,"fill.json"));
                Shared.Log("Fill persisted and acknowledged");
            } catch { code=409; body="{\"error\":\"fill conflict or invalid fill\"}"; }
        } else { code=404; body="{}"; }
        byte[] bytes=Encoding.UTF8.GetBytes(body);
        byte[] head=Encoding.ASCII.GetBytes("HTTP/1.1 "+code+" Result\r\nContent-Type: application/json\r\nContent-Length: "+bytes.Length+"\r\nConnection: close\r\n\r\n");
        stream.Write(head,0,head.Length); stream.Write(bytes,0,bytes.Length); stream.Flush();
    }
    static int Main(string[] args) {
        try {
            if(args.Length==1 && args[0]=="--self-test") return SelfTest();
            bool created;
            using(var mutex=new Mutex(true,"Local\\TradeGoTakionStubPhase1",out created)) {
                if(!created) throw new Exception("Stub already running; stop it before seeding");
                cfg=Shared.Load(); stateDir=Path.Combine(Shared.Root,"server_stub",Shared.Profile(cfg)=="LIMIT_EXTENDED" ? "state-limit-extended" : "state");
                if(args.Length==1 && (args[0]=="--seed-one-share" || args[0]=="--seed-limit")) {
                    if((args[0]=="--seed-one-share" && Shared.Profile(cfg)!="MARKET_DAY") || (args[0]=="--seed-limit" && Shared.Profile(cfg)!="LIMIT_EXTENDED")) throw new Exception("Seed flag does not match configured profile");
                    var signal=new Signal {key=Guid.NewGuid().ToString("N"),user=cfg.user,symbol=cfg.symbol,side="BUY",quantity=Shared.Quantity(cfg),type=Shared.Profile(cfg)=="LIMIT_EXTENDED" ? "LIMIT" : "MARKET",expiresUtc=DateTime.UtcNow.AddMinutes(10).ToString("O")};
                    Shared.WriteNew(Path.Combine(stateDir,"signal.json"),signal); Shared.Log("One demo signal created; expires in ten minutes. Start stub next."); return 0;
                }
                var cert=new X509Certificate2(Path.Combine(Shared.Root,"server_stub","local_certificate.pfx"),cfg.certificatePassword,X509KeyStorageFlags.DefaultKeySet); // not EphemeralKeySet: Windows TLS (SChannel) cannot serve with an ephemeral key, every handshake failed
                var listener=new TcpListener(IPAddress.Loopback,18443); listener.Start(4);
                Shared.Log("Local stub listening at https://localhost:18443; no production connections");
                for(;;) using(var client=listener.AcceptTcpClient()) {
                    client.ReceiveTimeout=5000; client.SendTimeout=5000;
                    try { using(var tls=new SslStream(client.GetStream(),false)) { tls.ReadTimeout=5000; tls.WriteTimeout=5000; tls.AuthenticateAsServer(cert,false,SslProtocols.Tls12,false); Handle(tls); } }
                    catch { Shared.Log("Request rejected or connection closed"); }
                }
            }
        } catch(Exception e) { Shared.Log("STOP: "+e.Message); return 1; }
    }
    static int SelfTest() {
        // No config, network, certificate, or Takion access in this test.
        string folder=Path.Combine(Shared.Root,"server_stub","state","tests-"+Guid.NewGuid().ToString("N"));
        string path=Path.Combine(folder,"fill.json");
        var signal=new Signal {key=new string('a',32),symbol="TEST",user="test",side="BUY",quantity=1,type="MARKET"};
        var fill=new Fill {key=signal.key,symbol="TEST",executionId="1",clientId="2",quantity=1,price=123.45m,position=1};
        AcceptFill(fill,signal,path);
        if(!AcceptFill(fill,signal,path).Contains("true,\"duplicate\":true")) throw new Exception("Duplicate test failed");
        fill.price=124m; bool conflict=false;
        try { AcceptFill(fill,signal,path); } catch { conflict=true; }
        if(!conflict || Shared.Read<Fill>(path).price!=123.45m) throw new Exception("Conflict test failed");
        fill.key=new string('b',32); bool wrongKey=false;
        try { AcceptFill(fill,signal,path); } catch { wrongKey=true; }
        if(!wrongKey) throw new Exception("Key isolation test failed");
        bool overwrite=false; try { Shared.WriteNew(path,fill); } catch(IOException) { overwrite=true; }
        if(!overwrite) throw new Exception("Durable create-only test failed");
        var settings=new Settings {user="test",symbol="TEST"}; Shared.Validate(signal,settings);
        signal.quantity=2; bool size=false; try { Shared.Validate(signal,settings); } catch { size=true; }
        if(!size) throw new Exception("Quantity gate test failed");
        var limitSettings=new Settings {user="test",symbol="TEST",profile="LIMIT_EXTENDED",quantity=1};
        var limitSignal=new Signal {key=new string('c',32),symbol="TEST",user="test",side="BUY",quantity=1,type="LIMIT"};
        Shared.Validate(limitSignal,limitSettings);
        limitSignal.type="MARKET"; bool profile=false; try { Shared.Validate(limitSignal,limitSettings); } catch { profile=true; }
        if(!profile) throw new Exception("Limit profile test failed");
        bool blocked=false; try { Shared.ShouldSubmit("READY",true); } catch { blocked=true; }
        if(!blocked || !Shared.ShouldSubmit("READY",false) || Shared.ShouldSubmit("NOT_READY",false) || Shared.ShouldSubmit("RECONCILE",true)) throw new Exception("Crash/retry submission gate failed");
        Shared.Log("PASS: duplicate fill, conflicting fill, key isolation, create-only persistence, market/limit profile gates, crash/retry submission gate"); return 0;
    }
}
