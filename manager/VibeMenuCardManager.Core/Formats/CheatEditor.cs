// Aether Card Manager, GPL-3.0-or-later.
// Changes a game's cheats by the console editor's rules (menu/launcher/chedit.c and chkai.c, BSD-3-Clause).
namespace VibeMenuCardManager.Core.Formats;

public sealed class CheatEditException(string message) : Exception(message);

public static class CheatEditor
{
    public const string Wheel = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.!%&'()/:+?";
    public static readonly byte[] Types = [0x00, 0x01, 0x03, 0x0D];
    public const int MaxActive = 30;                      // OM_CH_MAX_ACTIVE
    public const uint DefMaster = 0x06000914u, ResBase = 0x06002580u;
    public const ushort DefOpc = 0xC305;

    const uint HwLo = 0x06000000u, HwHi = 0x06100000u, LwLo = 0x00200000u, LwHi = 0x00300000u;
    const uint Stub = 0x06002800u, StubE = 0x06002D48u;   // a code past StubE lies in the game's own first program
    static bool In(uint a, uint lo, uint hi) => a >= lo && a < hi;

    /// <summary>Why a code cannot be used, or null.</summary>
    public static string? CodeProblem(uint addr, byte cmd)
    {
        if (Array.IndexOf(Types, cmd) < 0) return "The type must be 00, 01, 03 or 0D.";
        if (!In(addr, HwLo, HwHi) && !In(addr, LwLo, LwHi)) return "Not game RAM: the address must be 06xxxxxx or 002xxxxx.";
        if (cmd != 0x03 && (addr & 1u) != 0) return "A 16-bit code needs an even address.";
        if (In(addr, ResBase, StubE)) return "That is the in-game reset and cheat area, not the game.";
        if (In(addr, HwLo, StubE)) return "06000000-06002D47 is the BIOS and boot area.";
        return null;
    }

    /// <summary>Reads "ADDRESS:VALUE:TYPE" in hex; null, with the reason, when it is no such code.</summary>
    public static (uint Addr, ushort Value, byte Cmd)? ParseCode(string text, out string? why)
    {
        why = null;
        var p = (text ?? "").Trim().ToUpperInvariant().Replace(" ", "").Split(':');
        static bool Hex(string s, int n) => s.Length == n && s.All(Uri.IsHexDigit);
        if (p.Length != 3 || !Hex(p[0], 8) || !Hex(p[1], 4) || !Hex(p[2], 2)) { why = "A code is AAAAAAAA:VVVV:TT, in hex."; return null; }
        var c = (Convert.ToUInt32(p[0], 16), Convert.ToUInt16(p[1], 16), Convert.ToByte(p[2], 16));
        why = CodeProblem(c.Item1, c.Item3);
        return why == null ? c : null;
    }

    public static string CodeText((uint Addr, ushort Value, byte Cmd) c) => $"{c.Addr:X8}:{c.Value:X4}:{c.Cmd:X2}";

    /// <summary>A name with only the characters the console can enter; null with the reason otherwise.</summary>
    public static string? CleanName(string name, out string? why)
    {
        string n = (name ?? "").ToUpperInvariant().TrimEnd(' ');
        why = n.Length == 0 ? "The cheat needs a name."
            : n.Length > CheatPak.MaxName ? $"At most {CheatPak.MaxName} characters."
            : n.Any(ch => !Wheel.Contains(ch)) ? "Letters, digits, spaces and - . ! % & ' ( ) / : + ? only (the console's character set)." : null;
        return why == null ? n : null;
    }

    /// <summary>Where the cheat code goes: Kai's place, or our own when it has none or it lies in the stub; 0 when
    /// unusable.</summary>
    static uint Place(uint loc) => loc == 0 || In(loc, Stub, StubE) ? ResBase : loc;

    /// <summary>How many codes can be on at a launch.</summary>
    public static int Cap(CheatRecord r) => Place(r.Location) == ResBase || 4 * r.Cache4 >= MaxActive ? MaxActive : 4 * r.Cache4;

    /// <summary>The number of codes that are on. A required cheat counts as soon as any other is on.</summary>
    public static int Active(CheatRecord r)
    {
        int n = r.Cheats.Where(c => (c.Flags & CheatPak.CReq) == 0).Sum(c => CheatPak.ArmedCodes(c).Count);
        return n == 0 ? 0 : n + r.Cheats.Where(c => (c.Flags & CheatPak.CReq) != 0).Sum(c => c.Codes.Count);
    }

    /// <summary>The slots left, such as "30 - 29 = 1 slot left".</summary>
    public static string Slots(CheatRecord r)
    {
        int cap = Cap(r), a = Active(r), left = Math.Max(0, cap - a);
        return $"{cap} - {a} = {left} {(left == 1 ? "slot left" : "slots left")}";
    }

    /// <summary>The record for a game without cheats.</summary>
    public static CheatRecord Empty() => new(0, 0, 0, 0, 0, []);

    /// <summary>Gives a changed record Kai's default master code when it has none.</summary>
    static CheatRecord Changed(CheatRecord r, List<Cheat> cheats) =>
        (r.Flags & CheatPak.GMaster) != 0 ? r with { Cheats = cheats }
            : r with { MasterAddr = DefMaster, MasterValue = DefOpc, Location = 0, Cache4 = 8, Flags = (byte)(r.Flags | CheatPak.GMaster | CheatPak.GCwx), Cheats = cheats };

    static List<Cheat> Copy(CheatRecord r) => [.. r.Cheats.Select(c => c with { Codes = [.. c.Codes], Variants = c.Variants == null ? null : [.. c.Variants] })];

    static Cheat User(CheatRecord r, int i)
    {
        if (i < 0 || i >= r.Cheats.Count) throw new CheatEditException("No such cheat.");
        var c = r.Cheats[i];
        if ((c.Flags & CheatPak.CUser) == 0) throw new CheatEditException("Kai's own cheats are read only.");
        return c;
    }

    public static CheatRecord Toggle(CheatRecord r, int i)
    {
        if (i < 0 || i >= r.Cheats.Count) throw new CheatEditException("No such cheat.");
        var c = r.Cheats[i];
        if ((c.Flags & CheatPak.CHeader) != 0) throw new CheatEditException("That is a label row, not a cheat.");
        if ((c.Flags & CheatPak.CReq) != 0) throw new CheatEditException("Required: it is on with any other cheat.");
        if (c.Variants != null)                         // a cheat with variants: off clears them all, on ticks the first
        {
            if ((c.Flags & CheatPak.COn) == 0) return TickVariant(r, i, 0, true);
            var lo = Copy(r);
            lo[i] = c with { Variants = [.. c.Variants.Select(v => v with { On = false })], Flags = (byte)(c.Flags & ~CheatPak.COn) };
            return Changed(r, lo);
        }
        if ((c.Flags & CheatPak.COn) == 0 && Active(r) + c.Codes.Count > Cap(r))
            throw new CheatEditException("Not enough slots: " + Slots(r) + ".");
        var l = Copy(r);
        l[i] = c with { Flags = (byte)(c.Flags ^ CheatPak.COn) };
        return Changed(r, l);
    }

    /// <summary>Ticks or clears one variant. Refused when its codes no longer fit; the cheat is on while any variant is
    /// ticked.</summary>
    public static CheatRecord TickVariant(CheatRecord r, int i, int v, bool on)
    {
        if (i < 0 || i >= r.Cheats.Count) throw new CheatEditException("No such cheat.");
        var c = r.Cheats[i];
        if (c.Variants == null) throw new CheatEditException("That cheat has no choices.");
        if (v < 0 || v >= c.Variants.Count) throw new CheatEditException("No such choice.");
        if (on && !c.Variants[v].On && Active(r) + c.Codes.Count > Cap(r))
            throw new CheatEditException("Not enough slots: " + Slots(r) + ".");
        var l = Copy(r);
        l[i] = CheatPak.Tick(c, v, on);
        return Changed(r, l);
    }

    /// <summary>The amounts a variant can take, in order of the value they write: (index into CheatPak.Amounts, value).
    /// Empty when it has none.</summary>
    public static List<(int Index, ushort Value)> AmountChoices(Cheat c, int v)
    {
        if (!c.HasAmounts) return [];
        var o = new List<(int, ushort)>();
        ushort src = c.Variants![v].Fields[0].Value;
        for (int k = 0; k < CheatPak.Amounts.Length; k++)
        {
            ushort x = CheatPak.AmountValue(c with { Variants = [.. c.Variants.Select((y, j) => j == v ? y with { Amount = k } : y)] }, v);
            if (k > 0 && x == src) continue;
            o.Add((k, x));
        }
        return [.. o.OrderBy(t => t.Item2)];
    }

    /// <summary>Sets a variant's amount; `a` is an index into CheatPak.Amounts.</summary>
    public static CheatRecord SetAmount(CheatRecord r, int i, int v, int a)
    {
        if (i < 0 || i >= r.Cheats.Count) throw new CheatEditException("No such cheat.");
        var c = r.Cheats[i];
        if (!c.HasAmounts) throw new CheatEditException("That cheat has no amounts.");
        if (v < 0 || v >= c.Variants!.Count) throw new CheatEditException("No such choice.");
        if (a < 0 || a >= CheatPak.Amounts.Length) throw new CheatEditException("No such amount.");
        var l = Copy(r);
        l[i] = c with { Variants = [.. c.Variants.Select((y, j) => j == v ? y with { Amount = a } : y)], Codes = [.. c.Codes] };
        return Changed(r, l);
    }

    /// <summary>Ticks the variants in order while they fit, or clears them; with `only`, just those a search shows.</summary>
    public static CheatRecord TickAll(CheatRecord r, int i, bool on, IEnumerable<int>? only = null)
    {
        if (i < 0 || i >= r.Cheats.Count || r.Cheats[i].Variants == null) throw new CheatEditException("That cheat has no choices.");
        foreach (int v in only ?? Enumerable.Range(0, r.Cheats[i].Variants!.Count))
        {
            if (v < 0 || v >= r.Cheats[i].Variants!.Count) continue;
            if (r.Cheats[i].Variants![v].On == on) continue;
            if (on && Active(r) + r.Cheats[i].Codes.Count > Cap(r)) break;
            r = TickVariant(r, i, v, on);
        }
        return r;
    }

    /// <summary>A variant's name, else its number ("2/3").</summary>
    public static string VariantText(Cheat c, int v) =>
        (c.Variants![v].Label is string lb ? lb + " " : "") + $"{v + 1}/{c.Variants.Count}";

    /// <summary>"3 on", the name of the one ticked, or "" for none.</summary>
    public static string TickedText(Cheat c)
    {
        var on = Enumerable.Range(0, c.Variants!.Count).Where(k => c.Variants[k].On).ToList();
        return on.Count > 1 ? $"{on.Count} on" : on.Count == 1 ? c.Variants[on[0]].Label ?? $"#{on[0] + 1}" : "";
    }

    public static CheatRecord Add(CheatRecord r, string name, (uint Addr, ushort Value, byte Cmd) code)
    {
        if (r.Cheats.Count >= CheatPak.MaxCheats || r.Cheats.Sum(c => c.Codes.Count) >= CheatPak.MaxCodes) throw new CheatEditException($"This game's cheat list is full: a game holds up to {CheatPak.MaxCheats} cheats and {CheatPak.MaxCodes} codes (255 codes in one cheat).");
        string n = CleanName(name, out var why) ?? throw new CheatEditException(why!);
        if (CodeProblem(code.Addr, code.Cmd) is string bad) throw new CheatEditException(bad);
        var l = Copy(r);
        l.Add(new Cheat(n, CheatPak.CUser, [code]));                 // a new cheat starts switched off
        return Changed(r, l);
    }

    public static CheatRecord Rename(CheatRecord r, int i, string name)
    {
        var c = User(r, i);
        string n = CleanName(name, out var why) ?? throw new CheatEditException(why!);
        var l = Copy(r);
        l[i] = c with { Name = n, Codes = [.. c.Codes] };
        return Changed(r, l);
    }

    public static CheatRecord Delete(CheatRecord r, int i)
    {
        User(r, i);
        var l = Copy(r);
        l.RemoveAt(i);
        return Changed(r, l);
    }

    /// <summary>Replaces code `k` of one of the player's own cheats, or adds one when `k` is their number.</summary>
    public static CheatRecord PutCode(CheatRecord r, int i, int k, (uint Addr, ushort Value, byte Cmd) code)
    {
        var c = User(r, i);
        if (CodeProblem(code.Addr, code.Cmd) is string bad) throw new CheatEditException(bad);
        if (k < 0 || k > c.Codes.Count) throw new CheatEditException("No such code.");
        if (k == c.Codes.Count)
        {
            if (r.Cheats.Sum(x => x.Codes.Count) >= CheatPak.MaxCodes || c.Codes.Count >= 255) throw new CheatEditException($"This game's cheat list is full: a game holds up to {CheatPak.MaxCheats} cheats and {CheatPak.MaxCodes} codes (255 codes in one cheat).");
            if ((c.Flags & CheatPak.COn) != 0 && Active(r) + 1 > Cap(r)) throw new CheatEditException("Not enough slots: " + Slots(r) + ".");
        }
        var l = Copy(r);
        var codes = l[i].Codes;
        if (k == codes.Count) codes.Add(code); else codes[k] = code;
        return Changed(r, l);
    }

    public static CheatRecord DeleteCode(CheatRecord r, int i, int k)
    {
        var c = User(r, i);
        if (c.Codes.Count <= 1) throw new CheatEditException("A cheat keeps its last code: delete the cheat instead.");
        if (k < 0 || k >= c.Codes.Count) throw new CheatEditException("No such code.");
        var l = Copy(r);
        l[i].Codes.RemoveAt(k);
        return Changed(r, l);
    }
}
