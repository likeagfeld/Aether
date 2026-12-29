// Aether Card Manager, GPL-3.0-or-later.
// What the console found out about itself (DIAG.TXT), as answers in the feedback form.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

/// <summary>Turns DIAG.TXT into answers for "Your setup", which the player can correct.</summary>
public static class DetectedSetup
{
    public const string PadHint = "(a 3D Control Pad in digital (+) mode also shows as this)";
    const string StandardPad = "Standard pad (Model 2 / Japanese style)";

    public static Dictionary<string, string> Values(ConsoleSetup d)
    {
        var v = new Dictionary<string, string>();
        if (d.Area is { } a)
            v["console-region"] = a switch
            {
                ConsoleArea.Japan => "Japan", ConsoleArea.NorthAmerica => "USA", ConsoleArea.Europe => "Europe", ConsoleArea.Korea => "Korea",
                ConsoleArea.AsiaNtsc or ConsoleArea.AsiaPal => "Asia", _ => "Brazil",
            };
        if (d.SatiatorFirmware is int fw) v["satiator-firmware"] = $"FW{fw}";
        if (d.HasCartRom == true)
        {
            v["cart"] = "Action Replay / Pro Action Replay";
            if (d.CartRomIsPseudoSaturnKai) v["cart-ar"] = "Flashed with Pseudo Saturn Kai";
        }
        else if (d.HasCartBram == true)
        {
            v["cart"] = "Backup memory cart";
            if (d.CartBram is { } b) v["cart-backup-size"] = $"{b.SizeKb} KB";
        }
        else if (d.Cart is { } c)
            v["cart"] = c switch { CartKind.None => "None", CartKind.Ram1MB => "1MB RAM", CartKind.Ram4MB => "4MB RAM", _ => "Other (describe)" };
        Port(v, "port1", d.Port1);
        Port(v, "port2", d.Port2);
        if (d.Clock == ClockState.Unset) v["clock-prompt"] = "Yes";
        else if (d.Clock == ClockState.Ok) v["clock-prompt"] = "No";
        return v;
    }

    static void Port(Dictionary<string, string> v, string id, ControllerPort? p)
    {
        if (p == null) return;
        if (p.IsMultitap)
        {
            v[id] = "Multitap (6 Player)";
            v[id + "-tap-count"] = Math.Clamp(p.Devices.Count, 1, 6).ToString(System.Globalization.CultureInfo.InvariantCulture);
            v[id + "-tap-types"] = string.Join(", ", p.Devices.Select(ConsoleSetup.DescribeDevice));
            return;
        }
        string token = p.Devices.Count == 0 ? "NONE" : p.Devices[0].ToUpperInvariant();
        switch (token)
        {
            case "NONE": v[id] = "None"; break;
            case "PAD": v[id] = StandardPad; break;
            case "3DPAD_ANALOG": v[id] = "3D Control Pad"; v[id + "-3d-mode"] = "Analog (○)"; break;
            case "ANALOG": v[id] = "Mission Stick"; break;
            case "RACER": v[id] = "Arcade Racer"; break;
            case "MOUSE": v[id] = "Shuttle Mouse"; break;
            case "GUN": v[id] = "Virtua Gun / Stunner"; break;
            case "KEYBOARD": v[id] = "Keyboard (NetLink)"; break;
            default: v[id] = "USB adapter / other"; v[id + "-name"] = ConsoleSetup.DescribeDevice(token); break;
        }
    }

    /// <summary>DIAG.TXT, one KEY=VALUE a line, cut to `max` characters so that the link stays short.</summary>
    public static string RawText(ConsoleSetup d, int max = 1500)
    {
        string t = string.Join("\n", d.Raw.Select(kv => $"{kv.Key}={kv.Value}"));
        return t.Length <= max ? t : t[..max] + "\n...";
    }
}
