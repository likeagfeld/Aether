// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's cheat editor, with the console editor's rules (menu/launcher/chedit.c and chkai.c, M6 Task 28;
// BSD-3-Clause, re-implemented): one game's CHEATS.PAK record (SPEC §5.15).
//  - Any cheat but a label row switches on and off; switching one on is refused past the cap of enabled codes
//    (om_chk_cap: 30, or Kai's own cache at Kai's own place), with the slots left.
//  - Kai's own cheats are read only (a CHEATS.PAK update replaces them, SPEC §5.15 merge); the user's own (flag 0x02)
//    can be renamed, deleted, and have codes added, edited and deleted (never the last one). A new cheat comes with its
//    first code and starts off.
//  - A name is 1-30 characters of the console's name wheel (" A-Z0-9-.!%&'()/:+?"), trailing spaces dropped.
//  - A code is ADDRESS:VALUE:TYPE, type 00 (once at boot), 01 (16-bit), 03 (8-bit) or 0D (only if), refused with the
//    console's reason when it does not write game RAM (om_chk_code_ok).
//  - The record holds at most 255 cheats and 512 codes, a cheat 255 codes.
//  - A variant cheat (CHEATS.PAK version 3) has any number of its variants ticked (the console's L/R and A):
//    TickVariant ticks one within the cap, and a launch arms each ticked one; TickedText says what is ("3 on").
//  - Any change gives a record with no master Kai's default (om_chk_default_master).
// Every operation returns the new record, or throws CheatEditException with the console's message, worded in sentence
// case as the rest of the Card Manager is (the rules and checks are the console's).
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
    const uint Stub = 0x06002800u, StubE = 0x06002D48u;   // 0.2: a code past StubE is the game's IP (was 0x06004000)
    static bool In(uint a, uint lo, uint hi) => a >= lo && a < hi;

    /// <summary>om_chk_code_ok + om_chk_why: null when the code may be used, else the console's reason.</summary>
    public static string? CodeProblem(uint addr, byte cmd)
    {
        if (Array.IndexOf(Types, cmd) < 0) return "The type must be 00, 01, 03 or 0D.";
        if (!In(addr, HwLo, HwHi) && !In(addr, LwLo, LwHi)) return "Not game RAM: the address must be 06xxxxxx or 002xxxxx.";
        if (cmd != 0x03 && (addr & 1u) != 0) return "A 16-bit code needs an even address.";
        if (In(addr, ResBase, StubE)) return "That is the in-game reset and cheat area, not the game.";
        if (In(addr, HwLo, StubE)) return "06000000-06002D47 is the BIOS and boot area.";
        return null;
    }

    /// <summary>"ADDRESS:VALUE:TYPE" in hex (8:4:2 digits) -> the code, or a reason.</summary>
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

    /// <summary>A name as the wheel can spell it: upper-cased, trailing spaces dropped; null with the reason otherwise.</summary>
    public static string? CleanName(string name, out string? why)
    {
        string n = (name ?? "").ToUpperInvariant().TrimEnd(' ');
        why = n.Length == 0 ? "The cheat needs a name."
            : n.Length > CheatPak.MaxName ? $"At most {CheatPak.MaxName} characters."
            : n.Any(ch => !Wheel.Contains(ch)) ? "Letters, digits, spaces and - . ! % & ' ( ) / : + ? only (the console's character set)." : null;
        return why == null ? n : null;
    }

    /// <summary>om_chk_place: Kai's location, or our own block when absent or inside the stub; 0 when unusable.</summary>
    static uint Place(uint loc) => loc == 0 || In(loc, Stub, StubE) ? ResBase : loc;

    /// <summary>om_chk_cap: how many enabled codes a launch takes.</summary>
    public static int Cap(CheatRecord r) => Place(r.Location) == ResBase || 4 * r.Cache4 >= MaxActive ? MaxActive : 4 * r.Cache4;

    /// <summary>om_chk_active: the codes of the enabled cheats.
    /// A required cheat (CReq) counts whenever any other cheat is armed (chkai.c armed / any_on).</summary>
    public static int Active(CheatRecord r)
    {
        int n = r.Cheats.Where(c => (c.Flags & CheatPak.CReq) == 0).Sum(c => CheatPak.ArmedCodes(c).Count);
        return n == 0 ? 0 : n + r.Cheats.Where(c => (c.Flags & CheatPak.CReq) != 0).Sum(c => c.Codes.Count);
    }

    /// <summary>om_ced_slots: "30 - 29 = 1 slot left".</summary>
    public static string Slots(CheatRecord r)
    {
        int cap = Cap(r), a = Active(r), left = Math.Max(0, cap - a);
        return $"{cap} - {a} = {left} {(left == 1 ? "slot left" : "slots left")}";
    }

    /// <summary>A record for a game with none: no cheats, Kai's default master once it changes.</summary>
    public static CheatRecord Empty() => new(0, 0, 0, 0, 0, []);

    /// <summary>changed(): a record with no master gets Kai's default.</summary>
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
        if (c.Variants != null)                         // a variant cheat: off unticks them all, on ticks its first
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

    /// <summary>om_ch_tick, with the console's cap: variant v of variant cheat i ticked or not. Ticking one that would
    /// take the enabled codes past the cap is refused with the slots left; the cheat is on while any is ticked.</summary>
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

    /// <summary>The amounts variant v of variant cheat i may take, in the order of the value they write (the source's own
    /// once): (index into CheatPak.Amounts, the value). Empty for a cheat without amounts.</summary>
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

    /// <summary>om_ch_amount_step's write: variant v's amount becomes the choice a (an index into CheatPak.Amounts).</summary>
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

    /// <summary>Tick all (within the cap, in order: what does not fit stays off) or clear a family's variants -- only
    /// those listed in only (the ones a search shows), when given.</summary>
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

    /// <summary>A variant's name: its label, else its number ("2/3").</summary>
    public static string VariantText(Cheat c, int v) =>
        (c.Variants![v].Label is string lb ? lb + " " : "") + $"{v + 1}/{c.Variants.Count}";

    /// <summary>om_ced_row_text's summary: "3 on", the one ticked ("KEN", or "#2"), or "" with none.</summary>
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
        l.Add(new Cheat(n, CheatPak.CUser, [code]));                 // a new cheat starts off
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

    /// <summary>Code k of user cheat i replaced (k == its count: a code added after its last).</summary>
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
