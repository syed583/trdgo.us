using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

public sealed class Settings {
    public string user { get; set; }
    public string token { get; set; }
    public string bridgeToken { get; set; }
    public string certificateSha256 { get; set; }
    public string certificatePassword { get; set; }
    public string account { get; set; }
    public string symbol { get; set; }
    public string route { get; set; }
    public string profile { get; set; }
    public int quantity { get; set; }
}
public sealed class Signal {
    public string key { get; set; }
    public string user { get; set; }
    public string symbol { get; set; }
    public string side { get; set; }
    public int quantity { get; set; }
    public string type { get; set; }
    public string expiresUtc { get; set; }
}
public sealed class Fill {
    public string key { get; set; }
    public string symbol { get; set; }
    public string executionId { get; set; }
    public string clientId { get; set; }
    public int quantity { get; set; }
    public decimal price { get; set; }
    public int position { get; set; }
}
public static class Shared {
    public static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16384 };
    public static string Root { get { return Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "..", "..")); } }
    public static T Read<T>(string path) { return Json.Deserialize<T>(File.ReadAllText(path)); }
    public static Settings Load() {
        Settings s = Read<Settings>(Path.Combine(Root,"connector","local_secrets.json"));
        if (s == null || !Hex(s.token,64) || !Hex(s.bridgeToken,64) || !Hex(s.certificateSha256,64) ||
            String.IsNullOrEmpty(s.user) || String.IsNullOrEmpty(s.account) || String.IsNullOrEmpty(s.route) ||
            !Regex.IsMatch(s.symbol ?? "", "^[A-Z][A-Z0-9.]{0,9}$")) throw new Exception("Invalid local configuration");
        string profile=Profile(s); int quantity=Quantity(s);
        if ((profile!="MARKET_DAY" && profile!="LIMIT_EXTENDED") || quantity<1 || quantity>10 ||
            (profile=="MARKET_DAY" && quantity!=1)) throw new Exception("Invalid demo order profile");
        return s;
    }
    public static string Profile(Settings s) { return String.IsNullOrEmpty(s.profile) ? "MARKET_DAY" : s.profile; }
    public static int Quantity(Settings s) { return s.quantity==0 ? 1 : s.quantity; }
    public static bool Hex(string s,int length) { return s != null && s.Length == length && Regex.IsMatch(s,"^[a-f0-9]+$"); }
    public static void WriteNew(string path,object value) {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        byte[] data=Encoding.UTF8.GetBytes(Json.Serialize(value));
        using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,4096,FileOptions.WriteThrough)) { f.Write(data,0,data.Length); f.Flush(true); }
    }
    public static void Validate(Signal s,Settings cfg) {
        string type=Profile(cfg)=="LIMIT_EXTENDED" ? "LIMIT" : "MARKET";
        if(s==null || !Hex(s.key,32) || s.key.StartsWith("0000000000000000") || s.user!=cfg.user || s.symbol!=cfg.symbol || s.side!="BUY" || s.quantity!=Quantity(cfg) || s.type!=type)
            throw new Exception("Signal outside configured demo policy");
    }
    public static void ValidateFill(Fill f,Signal s) {
        uint execution, client;
        if(f==null || s==null || f.key!=s.key || f.symbol!=s.symbol || f.quantity!=s.quantity || f.price<=0 ||
            !uint.TryParse(f.executionId,out execution) || execution==0 || !uint.TryParse(f.clientId,out client) || client==0) throw new Exception("Invalid fill");
    }
    public static bool ShouldSubmit(string bridgeStatus,bool priorAttempt) {
        if(bridgeStatus!="READY") return false;
        if(priorAttempt) throw new Exception("Ambiguous prior submission: reconcile manually; no resend");
        return true;
    }
    public static void Log(string text) { Console.WriteLine(DateTime.UtcNow.ToString("O")+" "+text); }
}
