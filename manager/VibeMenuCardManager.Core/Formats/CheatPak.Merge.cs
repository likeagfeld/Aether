// Aether Card Manager, GPL-3.0-or-later.
// CheatPak: a release's cheats merged with the card's: the player's own cheats and what is on stay.
namespace VibeMenuCardManager.Core.Formats;

public static partial class CheatPak
{
    /// <summary>What a Kai cheat is recognized by after an update: its name in any case, and its number among those with
    /// the same name. Null for headings and the player's own.</summary>
    static List<(string, int)?> MergeNames(List<Cheat> cheats)
    {
        var seen = new Dictionary<string, int>();
        var names = new List<(string, int)?>();
        foreach (var c in cheats)
        {
            if ((c.Flags & (CHeader | CUser | CReq)) != 0) { names.Add(null); continue; }   // headings, the player's own and required cheats take nothing over
            string name = c.Name.ToUpperInvariant();
            int n = seen.GetValueOrDefault(name);
            seen[name] = n + 1;
            names.Add((name, n));
        }
        return names;
    }

    static string CodeText(IEnumerable<(uint Addr, ushort Value, byte Cmd)> codes) => string.Join(",", codes.Select(x => $"{x.Addr:X8}:{x.Value:X4}:{x.Cmd:X2}"));
    static string CodesId(Cheat c) => c.Name + "\0" + CodeText(c.Codes);

    /// <summary>What the card's record says about its cheats, the player's own left out: which are on, by name and by codes,
    /// and with which amount.</summary>
    sealed class CardChoices
    {
        public readonly Dictionary<(string, int), bool> OnByName = [];
        // a cheat with another name but the same codes is still the same cheat
        public readonly Dictionary<string, bool> OnByCodes = [];
        public readonly Dictionary<string, int> AmountByCodes = [];      // of the ticked variants
        public readonly Dictionary<(string, int), Cheat> VariantCheats = [];

        public CardChoices(List<Cheat> cheats)
        {
            foreach (var (name, c) in MergeNames(cheats).Zip(cheats))
            {
                if (name is not { } id) continue;
                OnByName[id] = (c.Flags & COn) != 0;
                if (c.Variants != null) VariantCheats[id] = c;
                if (c.Codes.Count == 0) continue;
                // Of a cheat with variants take each variant, not Codes, which is only the first.
                if (c.Variants == null) NoteCodes(CodeText(c.Codes), (c.Flags & COn) != 0);
                else
                    for (int k = 0; k < c.Variants.Count; k++)
                    {
                        string codes = CodeText(VarCodes(c, k));
                        NoteCodes(codes, c.Variants[k].On);
                        if (c.Variants[k].On && c.HasAmounts && c.Variants[k].Amount != 0) AmountByCodes[codes] = c.Variants[k].Amount;
                    }
            }
        }

        void NoteCodes(string codes, bool on) => OnByCodes[codes] = (OnByCodes.TryGetValue(codes, out bool was) && was) || on;
    }

    /// <summary>The new file's record with the card's choices and the player's own cheats. When that does not fit, the
    /// card's record comes back with Fitted false.</summary>
    public static (CheatRecord Record, bool Fitted) MergeRecord(CheatRecord old, CheatRecord shipped)
    {
        var choices = new CardChoices(old.Cheats);
        var cheats = MergeNames(shipped.Cheats).Zip(shipped.Cheats, (name, c) => c.Variants != null ? MergeVariants(c, name, choices) : MergeCheat(c, name, choices)).ToList();
        var have = cheats.Where(c => (c.Flags & CUser) != 0).Select(CodesId).ToHashSet();
        cheats.AddRange(old.Cheats.Where(c => (c.Flags & CUser) != 0 && !have.Contains(CodesId(c))).Select(c => new Cheat(c.Name, c.Flags, [.. c.Codes])));
        if (cheats.Count > MaxCheats || cheats.Sum(c => c.Codes.Count) > MaxCodes) return (old, false);
        var merged = shipped with { Cheats = cheats };
        try { EncodeRecord(merged); }                                   // throws when the record is too large
        catch (FormatException) { return (old, false); }
        return (merged, true);
    }

    static byte WithOn(byte flags, bool on) => on ? (byte)(flags | COn) : (byte)(flags & ~COn);

    static Cheat MergeCheat(Cheat c, (string, int)? name, CardChoices choices)
    {
        byte flags = c.Flags;
        if (name is { } id && (choices.OnByName.TryGetValue(id, out bool on) || (c.Codes.Count > 0 && choices.OnByCodes.TryGetValue(CodeText(c.Codes), out on))))
            flags = WithOn(flags, on);
        return new Cheat(c.Name, flags, [.. c.Codes]);
    }

    static Cheat MergeVariants(Cheat c, (string, int)? name, CardChoices choices)
    {
        var ticks = CarryTicks(c, name is { } id ? choices.VariantCheats.GetValueOrDefault(id) : null, choices.OnByCodes);
        var merged = c with { Codes = [.. c.Codes], Variants = [.. c.Variants!] };
        if (ticks != null)
            merged = merged with { Variants = [.. merged.Variants!.Select((v, k) => v with { On = ticks[k] })], Flags = WithOn(c.Flags, ticks.Any(t => t)) };
        if (!merged.HasAmounts) return merged;
        // the amount moves with the tick
        return merged with { Variants = [.. merged.Variants!.Select((v, k) => v with
            { Amount = v.On && choices.AmountByCodes.TryGetValue(CodeText(VarCodes(merged, k)), out int amount) ? amount : 0 })] };
    }

    /// <summary>The codes of every cheat and variant that is on.</summary>
    static HashSet<string> Armed(CheatRecord r)
    {
        var armed = new HashSet<string>();
        foreach (var c in r.Cheats)
            if (c.Variants != null) { for (int k = 0; k < c.Variants.Count; k++) if (c.Variants[k].On) armed.Add(CodeText(VarCodes(c, k))); }
            else if ((c.Flags & COn) != 0 && (c.Flags & CReq) == 0) armed.Add(CodeText(c.Codes));
        if (armed.Count > 0)                            // a required cheat is on with any other
            foreach (var c in r.Cheats.Where(c => (c.Flags & CReq) != 0)) armed.Add(CodeText(c.Codes));
        return armed;
    }

    /// <summary>How many cheats were on and are still there, but no longer on after the merge.</summary>
    public static int Narrowed(CheatRecord old, CheatRecord merged)
    {
        var user = old.Cheats.Where(c => (c.Flags & CUser) != 0).Select(c => CodeText(c.Codes)).ToHashSet();
        var have = new HashSet<string>();
        foreach (var c in merged.Cheats)
            if (c.Variants != null) for (int k = 0; k < c.Variants.Count; k++) have.Add(CodeText(VarCodes(c, k)));
            else have.Add(CodeText(c.Codes));
        var now = Armed(merged);
        return Armed(old).Count(x => !user.Contains(x) && have.Contains(x) && !now.Contains(x));
    }

    /// <summary>Ticks for a new cheat's variants: those whose codes were on, in this cheat or as cheats of their own, then
    /// those with the label of a ticked one. Null when the card says nothing.</summary>
    static List<bool>? CarryTicks(Cheat shipped, Cheat? onCard, Dictionary<string, bool> onByCodes)
    {
        var codes = Enumerable.Range(0, shipped.Variants!.Count).Select(k => CodeText(VarCodes(shipped, k))).ToList();
        if (onCard == null && !codes.Any(onByCodes.ContainsKey)) return null;
        var ticks = codes.Select(x => onByCodes.TryGetValue(x, out bool on) && on).ToList();
        if (onCard == null) return ticks;
        var shippedCodes = codes.ToHashSet();
        for (int k = 0; k < onCard.Variants!.Count; k++)
        {
            var old = onCard.Variants[k];
            if (!old.On || old.Label == null || shippedCodes.Contains(CodeText(VarCodes(onCard, k)))) continue;
            int same = Enumerable.Range(0, shipped.Variants.Count).FirstOrDefault(j => shipped.Variants[j].Label == old.Label && !ticks[j], -1);
            if (same >= 0) ticks[same] = true;
        }
        return ticks;
    }

    static bool SameRecords(Dictionary<string, CheatRecord> a, Dictionary<string, CheatRecord> b) =>
        a.Count == b.Count && a.All(kv => b.TryGetValue(kv.Key, out var o) && EncodeRecord(o).AsSpan().SequenceEqual(EncodeRecord(kv.Value)));

    /// <summary>Merges a release's file into the card's. A record that cannot be read is reported and left out; when the
    /// file itself cannot be read, none of it is used. Merging the same file again changes nothing.</summary>
    public static (byte[] Data, CheatMergeReport Report) Merge(byte[]? old, byte[] shipped, uint date = PakDate)
    {
        var newRecs = Read(shipped);
        if (old == null) return (shipped, new CheatMergeReport(0, 0, [], null));
        Dictionary<string, CheatRecord> oldRecs;
        List<string> unreadable;
        try { (oldRecs, unreadable) = ReadSalvage(old); }
        catch (Exception e) when (e is FormatException or ArgumentException) { return (shipped, new CheatMergeReport(0, 0, [], e.Message)); }
        var result = new Dictionary<string, CheatRecord>(newRecs);
        int merged = 0, cardOnly = 0, narrowed = 0;
        var unfitted = new List<string>();
        foreach (var (key, oldRec) in oldRecs)
        {
            if (!result.TryGetValue(key, out var newRec))
            {
                result[key] = oldRec;
                cardOnly++;
                continue;
            }
            var (record, fitted) = MergeRecord(oldRec, newRec);
            result[key] = record;
            merged++;
            narrowed += Narrowed(oldRec, record);
            if (!fitted) unfitted.Add(key);
        }
        var report = new CheatMergeReport(merged, cardOnly, unfitted, null, narrowed, unreadable);
        return SameRecords(result, newRecs) ? (shipped, report) : (Write(result, date), report);
    }
}
