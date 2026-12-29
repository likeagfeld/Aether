// Aether Card Manager, GPL-3.0-or-later.
// Reads /aether/DIAG.TXT, what the menu found out about the console. A value that is UNKNOWN or missing is null here.
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.Core.Formats;

/// <summary>The console's area letter (AREA).</summary>
public enum ConsoleArea { Japan, AsiaNtsc, NorthAmerica, SouthAmericaNtsc, Korea, AsiaPal, Europe, SouthAmericaPal }

/// <summary>VIDEO.</summary>
public enum VideoStandard { Ntsc60, Pal50 }

/// <summary>The kind of expansion cartridge (CART).</summary>
public enum CartKind { None, Ram1MB, Ram4MB, Other }

/// <summary>RTC. Unset: not set since the battery died or was taken out. Bad: set, but not a real date.</summary>
public enum ClockState { Ok, Unset, Bad }

/// <summary>LOADER, the card's default.</summary>
public enum DefaultLoader { Auto, Cwx, Jhl }

/// <summary>A backup memory's free and total blocks and its size.</summary>
public sealed record BackupMemoryUsage(int FreeBlocks, int TotalBlocks, int SizeKb);

/// <summary>One controller port, with its devices in order. A multitap with at most one device shows up as that device
/// alone. Tokens are kept as written.</summary>
public sealed record ControllerPort(bool IsMultitap, IReadOnlyList<string> Devices)
{
    /// <summary>Nothing is connected.</summary>
    public bool IsEmpty => !IsMultitap && Devices.Count == 0;

    /// <summary>The port in words, such as "Multitap: Control Pad, Control Pad".</summary>
    public string Describe() =>
        IsMultitap ? "Multitap: " + string.Join(", ", Devices.Select(ConsoleSetup.DescribeDevice))
        : Devices.Count == 0 ? "Nothing connected" : ConsoleSetup.DescribeDevice(Devices[0]);
}

public sealed partial class ConsoleSetup
{
    /// <summary>The file's path on the card.</summary>
    public const string RelativePath = CardPaths.Folder + "/DIAG.TXT";
    /// <summary>The newest format this was written for; a newer one is read as well as possible.</summary>
    public const int SupportedFormat = 1;
    const string Unknown = "UNKNOWN";

    /// <summary>Every line by its key in capitals, also unknown ones; the last one counts.</summary>
    public IReadOnlyDictionary<string, string> Raw { get; }

    /// <summary>FORMAT, or null.</summary>
    public int? FormatVersion { get; }
    /// <summary>The file is from a newer menu: fields may be missing or mean something else.</summary>
    public bool IsNewerFormat => FormatVersion > SupportedFormat;

    /// <summary>The menu's version, such as "0.1".</summary>
    public string? AetherVersion { get; }
    /// <summary>The build after the version, such as "2bd1de1 2026-11-25"; null without one.</summary>
    public string? AetherBuild { get; }

    /// <summary>When the menu last wrote the file, by the console's clock. It writes only when something other than the
    /// date changed, so this is not the last start.</summary>
    public DateTime? WrittenOn { get; }

    public int? SatiatorFirmware { get; }
    /// <summary>The version as the firmware itself reports it.</summary>
    public string? SatiatorFirmwareRaw { get; }

    /// <summary>The BIOS's own 16-character header.</summary>
    public string? Bios { get; }
    /// <summary>The version in it, such as "1.01"; null for a header of another form.</summary>
    public string? BiosVersion { get; }
    /// <summary>The date in it, or null.</summary>
    public DateOnly? BiosDate { get; }
    /// <summary>"Hi-Saturn" or "V-Saturn" when the header says so; null means unknown, not a standard Saturn.</summary>
    public string? BiosFamilyHint { get; }

    public ConsoleArea? Area { get; }
    /// <summary>The console's raw area code, 0-15, from which Area comes.</summary>
    public int? AreaCode { get; }
    public VideoStandard? Video { get; }

    public CartKind? Cart { get; }
    /// <summary>The cartridge's id byte: 0x5A is 1 MB, 0x5C is 4 MB, 0xFF none.</summary>
    public byte? CartId { get; }
    /// <summary>Whether a backup memory cartridge is there; null when unknown.</summary>
    public bool? HasCartBram { get; }
    /// <summary>How full it is.</summary>
    public BackupMemoryUsage? CartBram { get; }
    /// <summary>Whether a cartridge with a program is there; null when unknown.</summary>
    public bool? HasCartRom { get; }
    /// <summary>What the cartridge says of itself.</summary>
    public string? CartRom { get; }
    /// <summary>True for a cartridge with Pseudo Saturn Kai.</summary>
    public bool CartRomIsPseudoSaturnKai => CartRom != null && CartRom.Split(' ')[0].Equals("PSKAI", StringComparison.OrdinalIgnoreCase);

    /// <summary>Whether a modem is there. The menu has no safe way to find out yet, so it is null for now.</summary>
    public bool? NetLink { get; }

    public ControllerPort? Port1 { get; }
    public ControllerPort? Port2 { get; }

    public ClockState? Clock { get; }

    /// <summary>How full the console's own backup memory is; null when unknown or not formatted.</summary>
    public BackupMemoryUsage? Bram { get; }
    public bool BramUnformatted => Is("BRAM", "UNFORMATTED");

    /// <summary>The number of games on the card.</summary>
    public int? Games { get; }
    public DefaultLoader? Loader { get; }

    [GeneratedRegex("^[A-Z0-9_]+$")] private static partial Regex KeyRe();
    [GeneratedRegex(@"^(\d+)/(\d+) (\d+)KB$", RegexOptions.IgnoreCase)] private static partial Regex UsageRe();
    [GeneratedRegex(@"^BTR.\d\.\d\d..(\d\d)(\d\d)(\d\d)$")] private static partial Regex BiosRe();
    [GeneratedRegex("^[0-9A-Fa-f]{2}$")] private static partial Regex HexByteRe();

    ConsoleSetup(Dictionary<string, string> raw)
    {
        Raw = raw;
        FormatVersion = Int("FORMAT");

        if (Value("AETHER") is { } ae)
        {
            int sp = ae.IndexOf(' ');
            AetherVersion = sp < 0 ? ae : ae[..sp];
            string rest = sp < 0 ? "" : ae[(sp + 1)..].Trim();
            AetherBuild = rest.Length == 0 ? null : rest;
        }

        if (Value("DATE") is { } d && DateTime.TryParseExact(d, "yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture,
                DateTimeStyles.None, out var w))
            WrittenOn = w;

        SatiatorFirmware = Int("SATIATOR_FW");
        SatiatorFirmwareRaw = Value("SATIATOR_FW_RAW");

        Bios = Value("BIOS");
        if (Bios != null && BiosRe().Match(Bios) is { Success: true } bm)
        {
            int yy = int.Parse(bm.Groups[1].Value, CultureInfo.InvariantCulture);
            int mm = int.Parse(bm.Groups[2].Value, CultureInfo.InvariantCulture);
            int dd = int.Parse(bm.Groups[3].Value, CultureInfo.InvariantCulture);
            if (mm is >= 1 and <= 12 && dd >= 1 && dd <= DateTime.DaysInMonth(1900 + yy, mm))
            {
                BiosVersion = Bios[4..8];
                BiosDate = new DateOnly(1900 + yy, mm, dd);
                BiosFamilyHint = Bios[9] switch { 'H' => "Hi-Saturn", 'J' => "V-Saturn", _ => null };
            }
        }

        Area = Upper("AREA") switch
        {
            "J" => ConsoleArea.Japan, "T" => ConsoleArea.AsiaNtsc, "U" => ConsoleArea.NorthAmerica,
            "B" => ConsoleArea.SouthAmericaNtsc, "K" => ConsoleArea.Korea, "A" => ConsoleArea.AsiaPal,
            "E" => ConsoleArea.Europe, "L" => ConsoleArea.SouthAmericaPal, _ => null,
        };
        AreaCode = Int("AREA_CODE") is int ac and >= 0 and <= 15 ? ac : null;
        Video = Upper("VIDEO") switch { "NTSC60" => VideoStandard.Ntsc60, "PAL50" => VideoStandard.Pal50, _ => null };

        Cart = Upper("CART") switch
        {
            "NONE" => CartKind.None, "RAM1MB" => CartKind.Ram1MB, "RAM4MB" => CartKind.Ram4MB, "OTHER" => CartKind.Other, _ => null,
        };
        if (Value("CART_ID") is { } cid && HexByteRe().IsMatch(cid))
            CartId = byte.Parse(cid, NumberStyles.HexNumber, CultureInfo.InvariantCulture);

        (HasCartBram, CartBram) = Upper("CART_BRAM") switch
        {
            null => (null, null),
            "NONE" => (false, null),
            _ => Usage(Value("CART_BRAM")!) is { } u ? (true, u) : ((bool?)null, (BackupMemoryUsage?)null),
        };
        (HasCartRom, CartRom) = Upper("CART_ROM") switch
        {
            null => ((bool?)null, (string?)null),
            "NONE" => (false, null),
            _ => (true, Value("CART_ROM")),
        };

        NetLink = Upper("NETLINK") switch { "YES" => true, "NO" => false, _ => null };
        Port1 = Port(Upper("PORT1"));
        Port2 = Port(Upper("PORT2"));
        Clock = Upper("RTC") switch { "OK" => ClockState.Ok, "UNSET" => ClockState.Unset, "BAD" => ClockState.Bad, _ => null };
        Bram = Value("BRAM") is { } b ? Usage(b) : null;
        Games = Int("GAMES") is int g and >= 0 ? g : null;
        Loader = Upper("LOADER") switch { "AUTO" => DefaultLoader.Auto, "CWX" => DefaultLoader.Cwx, "JHL" => DefaultLoader.Jhl, _ => null };
    }

    /// <summary>Reads the text; never throws and skips lines without '='.</summary>
    public static ConsoleSetup Parse(string text)
    {
        var raw = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (string line in text.TrimStart('﻿').Split('\n'))
        {
            string s = line.TrimEnd('\r').Trim(' ', '\t');
            if (s.Length == 0 || s[0] == '#') continue;
            int eq = s.IndexOf('=');
            if (eq <= 0) continue;
            string key = s[..eq].Trim(' ', '\t').ToUpperInvariant();
            if (!KeyRe().IsMatch(key)) continue;
            raw[key] = s[(eq + 1)..].Trim(' ', '\t');
        }
        return new ConsoleSetup(raw);
    }

    /// <summary>Reads the card's file; null when it is missing or cannot be read.</summary>
    public static ConsoleSetup? TryLoad(string cardRoot)
    {
        try
        {
            string path = Path.Combine(cardRoot, CardPaths.Folder, "DIAG.TXT");
            return File.Exists(path) ? Parse(File.ReadAllText(path, Encoding.ASCII)) : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            return null;
        }
    }

    /// <summary>A device in words, such as "3D Control Pad (analog mode)"; an unknown one comes back as written.</summary>
    public static string DescribeDevice(string token) => token.ToUpperInvariant() switch
    {
        "PAD" => "Control Pad (or 3D Control Pad in digital mode)",
        "3DPAD_ANALOG" => "3D Control Pad (analog mode)",
        "ANALOG" => "Analog stick (e.g. Mission Stick)",
        "RACER" => "Arcade Racer",
        "MOUSE" => "Mouse",
        "GUN" => "Light gun",
        "KEYBOARD" => "Keyboard",
        "MD3PAD" => "Mega Drive 3-button pad",
        "MD6PAD" => "Mega Drive 6-button pad",
        "MDMOUSE" => "Mega Drive mouse",
        "NONE" => "Nothing connected",
        var t when t.StartsWith("ID_", StringComparison.Ordinal) && HexByteRe().IsMatch(t[3..]) => $"Unrecognised peripheral (ID {t[3..]})",
        _ => token,
    };

    string? Value(string key) => Raw.TryGetValue(key, out var v) && v.Length > 0 && !v.Equals(Unknown, StringComparison.OrdinalIgnoreCase) ? v : null;

    string? Upper(string key) => Value(key)?.ToUpperInvariant();

    bool Is(string key, string word) => Upper(key) == word;

    int? Int(string key) =>
        Value(key) is { } v && int.TryParse(v, NumberStyles.None, CultureInfo.InvariantCulture, out int n) ? n : null;

    static BackupMemoryUsage? Usage(string v)
    {
        var m = UsageRe().Match(v);
        if (!m.Success) return null;
        int I(int g) => int.TryParse(m.Groups[g].Value, NumberStyles.None, CultureInfo.InvariantCulture, out int n) ? n : -1;
        int f = I(1), t = I(2), k = I(3);
        return f < 0 || t < 0 || k < 0 ? null : new BackupMemoryUsage(f, t, k);
    }

    static ControllerPort? Port(string? v)
    {
        if (v == null) return null;
        if (v == "NONE") return new ControllerPort(false, []);
        if (v.StartsWith("MULTITAP:", StringComparison.Ordinal))
        {
            var devs = v["MULTITAP:".Length..].Split(',').Select(t => t.Trim()).ToList();
            return devs.Any(t => t.Length == 0) ? null : new ControllerPort(true, devs);
        }
        return v.Contains(',') || v.Contains(' ') ? null : new ControllerPort(false, [v]);
    }
}
