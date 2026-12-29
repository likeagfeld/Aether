// Aether Card Manager, GPL-3.0-or-later.
// What the console found out about itself (DIAG.TXT), as answers in the feedback form.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

/// <summary>Turns DIAG.TXT into answers for "Your setup", which the player can correct.</summary>
public static class DetectedSetup
{
    public const string PadHint = "(a 3D Control Pad in digital (+) mode also shows as this)";
    const string StandardPad = "Standard pad (Model 2 / Japanese style)";

    public static Dictionary<string, string> Values(ConsoleSetup setup)
    {
        var answers = new Dictionary<string, string>();
        if (setup.Area is { } area)
            answers["console-region"] = area switch
            {
                ConsoleArea.Japan => "Japan", ConsoleArea.NorthAmerica => "USA", ConsoleArea.Europe => "Europe", ConsoleArea.Korea => "Korea",
                ConsoleArea.AsiaNtsc or ConsoleArea.AsiaPal => "Asia", _ => "Brazil",
            };
        if (setup.SatiatorFirmware is int fw) answers["satiator-firmware"] = $"FW{fw}";
        if (setup.HasCartRom == true)
        {
            answers["cart"] = "Action Replay / Pro Action Replay";
            if (setup.CartRomIsPseudoSaturnKai) answers["cart-ar"] = "Flashed with Pseudo Saturn Kai";
        }
        else if (setup.HasCartBram == true)
        {
            answers["cart"] = "Backup memory cart";
            if (setup.CartBram is { } b) answers["cart-backup-size"] = $"{b.SizeKb} KB";
        }
        else if (setup.Cart is { } cart)
            answers["cart"] = cart switch { CartKind.None => "None", CartKind.Ram1MB => "1MB RAM", CartKind.Ram4MB => "4MB RAM", _ => "Other (describe)" };
        Port(answers, "port1", setup.Port1);
        Port(answers, "port2", setup.Port2);
        if (setup.Clock == ClockState.Unset) answers["clock-prompt"] = "Yes";
        else if (setup.Clock == ClockState.Ok) answers["clock-prompt"] = "No";
        return answers;
    }

    static void Port(Dictionary<string, string> answers, string id, ControllerPort? port)
    {
        if (port == null) return;
        if (port.IsMultitap)
        {
            answers[id] = "Multitap (6 Player)";
            answers[id + "-tap-count"] = Math.Clamp(port.Devices.Count, 1, 6).ToString(System.Globalization.CultureInfo.InvariantCulture);
            answers[id + "-tap-types"] = string.Join(", ", port.Devices.Select(ConsoleSetup.DescribeDevice));
            return;
        }
        string token = port.Devices.Count == 0 ? "NONE" : port.Devices[0].ToUpperInvariant();
        switch (token)
        {
            case "NONE": answers[id] = "None"; break;
            case "PAD": answers[id] = StandardPad; break;
            case "3DPAD_ANALOG": answers[id] = "3D Control Pad"; answers[id + "-3d-mode"] = "Analog (○)"; break;
            case "ANALOG": answers[id] = "Mission Stick"; break;
            case "RACER": answers[id] = "Arcade Racer"; break;
            case "MOUSE": answers[id] = "Shuttle Mouse"; break;
            case "GUN": answers[id] = "Virtua Gun / Stunner"; break;
            case "KEYBOARD": answers[id] = "Keyboard (NetLink)"; break;
            default: answers[id] = "USB adapter / other"; answers[id + "-name"] = ConsoleSetup.DescribeDevice(token); break;
        }
    }

    /// <summary>DIAG.TXT, one KEY=VALUE a line, cut to `max` characters so that the link stays short.</summary>
    public static string RawText(ConsoleSetup setup, int max = 1500)
    {
        string text = string.Join("\n", setup.Raw.Select(kv => $"{kv.Key}={kv.Value}"));
        return text.Length <= max ? text : text[..max] + "\n...";
    }
}
