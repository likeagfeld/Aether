// Aether Card Manager, GPL-3.0-or-later.
// What the adapter's two programs answer, written down from their source. Compared with the answers of a run of both
// programs in the emulator, every field and its kind: full status, full unknown, full door and its "no header",
// door state, door yes. Only from the source: a password, online, no BlueRetro, and the first program's refusals. "full" is the
// full firmware beside BlueRetro, "door" the small first program. The stand-in can change a value, never add a field.
using System.Net;
using System.Text;
using System.Text.Json.Nodes;

namespace VibeMenuCardManager.Tests.Adapter;

public static class RealAnswers
{
    /// <summary>name | status | body</summary>
    public const string Written = """
full status | 200 | {"product":"Aether WiFi Adapter","version":"0.1.2","variant":"net","mode":"home","ssid":"home net","pass_set":true,"ip":"10.0.2.15","rssi":0,"bssid":"","channel":0,"ap":"","helper":"","admin_set":false,"pending_restart":false,"uptime_s":9,"port":{"linked":false,"awake":false,"mode":0,"last_contact_ms":-1,"frames":0,"steps":0,"up_ok":0,"up_bytes":0,"up_refused":0,"up_dup":0,"down_ok":0,"down_bytes":0,"down_resent":0,"dropped":0,"knocks":0,"sleeps":0,"worst_answer_us":0.0,"up_per_s":0,"down_per_s":0},"fw":{"slot":"","slot_size":0,"image_size":0}}
full page | 200 | <!doctype html>
full unknown | 405 | Specified method is invalid for this resource
full door, no header | 403 | {"ok":false,"msg":"Not from here."}
full door, password | 401 | {"ok":false,"msg":"adapter password needed"}
full door, online | 200 | {"ok":false,"msg":"The Saturn is online. Do this after the game."}
full door, no BlueRetro | 200 | {"ok":false,"msg":"There is no BlueRetro beside this firmware."}
full door | 200 | {"ok":true,"msg":""}
door state | 200 | {"door":"1","ok":true,"why":"","blueretro":"v25.04","start":0,"kept":false,"net":"home","ssid":"home net","full":"","busy":false,"have":0,"total":0,"text":"","leaving":false}
door, no header | 403 | only from the adapter's own page
door, password | 401 | adapter password needed
door yes | 200 | {"ok":true,"have":0,"total":0,"msg":""}
door no | 200 | {"ok":false,"have":0,"total":0,"msg":"Not now."}
""";

    /// <summary>Agreed in PROTOCOL.md, in no built firmware yet.</summary>
    static readonly string[] s_coming = ["update"];

    static readonly Dictionary<string, (int Status, string Body)> s_all =
        Written.Split('\n').Select(l => l.Trim('\r').Split(" | ", 3)).Where(p => p.Length == 3).ToDictionary(p => p[0], p => (int.Parse(p[1]), p[2]));

    public static HttpResponseMessage Say(string name, params (string Field, JsonNode? Value)[] with)
    {
        var (status, body) = s_all[name];
        if (with.Length > 0)
        {
            var o = JsonNode.Parse(body)!.AsObject();
            foreach (var (field, value) in with)
            {
                if (name == "full status" && s_coming.Contains(field)) { o[field] = value; continue; }
                Assert.True(o.ContainsKey(field), $"the real answer \"{name}\" has no \"{field}\"");
                Assert.Equal(Kind(o[field]), Kind(value));
                o[field] = value;
            }
            body = o.ToJsonString();
        }
        return new((HttpStatusCode)status) { Content = new StringContent(body, Encoding.UTF8, body.StartsWith('{') ? "application/json" : "text/html") };
    }
    static string Kind(JsonNode? n) => n!.GetValueKind() is var k && k is System.Text.Json.JsonValueKind.True or System.Text.Json.JsonValueKind.False ? "yes or no" : k.ToString();
}
