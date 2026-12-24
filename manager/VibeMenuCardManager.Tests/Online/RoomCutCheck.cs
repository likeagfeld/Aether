// Aether Card Manager, GPL-3.0-or-later.
// A lobby update cut at every sector, then the put-back cut at every sector: what must hold of the disc and of
// ROOM.UPD after each cut. One check for the real put-back (RoomDiscTests) and for wrong ones (the mutation tests,
// which must each be caught here), so a rule that is not checked cannot pass for both.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public static class RoomCutCheck
{
    public const string TrackName = "T SWITCHBOARD (Track 01).bin";
    /// <summary>A put-back cut "nowhere": it runs to its end.</summary>
    public const int None = int.MinValue;

    public delegate void PutBackFn(string track, string journal, Action<int>? wrote);

    public static void Real(string track, string journal, Action<int>? wrote) => RoomDisc.PutBack(track, journal, wrote);

    /// <summary>A put-back that writes another list of sectors than the real one (or removes ROOM.UPD first).</summary>
    public static PutBackFn Doctored(Func<List<RoomDisc.Write>, List<RoomDisc.Write>> doctor, bool removeFirst = false) => (track, journal, wrote) =>
    {
        var plan = doctor(RoomDisc.PutBackWrites(journal) ?? throw new InvalidOperationException("no put-back for this ROOM.UPD"));
        if (removeFirst) File.Delete(journal);
        RoomDisc.Apply(track, plan, wrote);
        File.Delete(journal);
    };

    static bool Same(byte[] a, byte[] b) => a.AsSpan().SequenceEqual(b);

    /// <summary>Every rule broken, each as "forward cut F, put-back cut P: what". An update of `before` to `program`
    /// (the disc `after`) is cut after each of forwardCuts (-1: ROOM.UPD written, no sector yet; 1..n: after that
    /// sector; 0: all in, not read back); from each such disc `putBack` is cut after each of backCuts (None: not cut).
    /// Not cut, it must leave the old disc and no ROOM.UPD. Cut, it must have stopped, ROOM.UPD must be there byte
    /// for byte, the disc may say ids only when it is wholly the old or the new one, and from that disc BOTH ways
    /// must still finish: RoomDisc.Resume to the new disc, RoomDisc.PutBack to the old one, ROOM.UPD gone each time.</summary>
    public static List<string> Violations(byte[] before, byte[] after, byte[] program, PutBackFn putBack, int[]? forwardCuts = null, int[]? backCuts = null)
    {
        var bad = new List<string>();
        int n = RoomDisc.Plan(before, program)!.Count;
        using var t = new TempCard();
        string track = Path.Combine(t.Dir, TrackName), journal = Path.Combine(t.Dir, "ROOM.UPD");
        foreach (int c in forwardCuts ?? [-1, .. Enumerable.Range(1, n), 0])
        {
            File.WriteAllBytes(track, before);
            File.Delete(journal);
            try
            {
                RoomDisc.Update(track, program, journal, k => { if (k == c) throw new IOException("the card was pulled"); });
                bad.Add($"forward cut {c}: the update did not stop");
                continue;
            }
            catch (IOException) { }
            byte[] half = File.ReadAllBytes(track), kept = File.ReadAllBytes(journal);
            foreach (int p in backCuts ?? [None, .. Enumerable.Range(1, n), 0])
            {
                string at = $"forward cut {c}, put-back cut {(p == None ? "none" : p)}";
                File.WriteAllBytes(track, half);
                File.WriteAllBytes(journal, kept);
                bool stopped = false;
                try { putBack(track, journal, k => { if (k == p) throw new IOException("the card was pulled"); }); }
                catch (IOException) { stopped = true; }
                byte[] now = File.ReadAllBytes(track);
                if (p == None)
                {
                    if (stopped) bad.Add(at + ": it stopped");
                    if (!Same(now, before)) bad.Add(at + ": not the old disc");
                    if (File.Exists(journal)) bad.Add(at + ": ROOM.UPD left");
                    continue;
                }
                if (!stopped) bad.Add(at + ": it did not stop");
                if (!File.Exists(journal)) { bad.Add(at + ": ROOM.UPD removed before the disc was whole"); continue; }
                if (!Same(File.ReadAllBytes(journal), kept)) bad.Add(at + ": ROOM.UPD changed");
                bool whole = Same(now, before) || Same(now, after);
                if (DiscStamp.Read(track) is { } f && DiscStamp.Parse(f) != null && !whole) bad.Add(at + ": the disc says ids and is neither the old disc nor the new one");
                // from here both ways finish
                try
                {
                    if (!RoomDisc.Resume(track, journal) || !Same(File.ReadAllBytes(track), after) || File.Exists(journal)) bad.Add(at + ": finishing it does not give the new disc");
                }
                catch (Exception e) when (e is IOException or RoomDiscException) { bad.Add(at + ": finishing it fails: " + e.Message); }
                File.WriteAllBytes(track, now);
                File.WriteAllBytes(journal, kept);
                try
                {
                    if (!RoomDisc.PutBack(track, journal) || !Same(File.ReadAllBytes(track), before) || File.Exists(journal)) bad.Add(at + ": putting it back does not give the old disc");
                }
                catch (Exception e) when (e is IOException or RoomDiscException) { bad.Add(at + ": putting it back fails: " + e.Message); }
            }
        }
        return bad;
    }
}
