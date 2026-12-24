// Aether Card Manager, GPL-3.0-or-later.
// The room program of the online discs on a card, updated in place (RoomDisc) to the one the feed names as the
// game's newest (its "room_programs" and each game's "rooms": online/tools/mkrooms.py's list, which the helper reads
// too). Which disc a card has is read from the disc's own stamp (DiscStamp), the only source: a disc without a
// readable stamp, or one the game's rows do not name, is never offered an update here. An update changes the room
// program only, so it is offered only to the newest row with the same game data, and the disc it gives must be the
// one that row names (the second checksum it sends).
//
// One update at a time: what is to be written is kept in /aether/ROOM.UPD while it is, with the disc's card folder in
// it and the old bytes of every sector it writes to. A card that stops in an update gets that disc put back to the old
// one from them at once (PutBackPending), so that every disc is the old one or the new one when the player is told;
// only a card that takes no write at all leaves a disc part-way, with ROOM.UPD kept to finish it or put it back
// later. A cut-off update leaves a disc whose SB.BIN has no size, which nothing reads as an online disc, so it is
// finished (ResumePending) before the card's lists are written, by whoever writes them: Save changes, a card build and
// the list written after discs are made. The card is written to only through CardFs (its confirmed volume).
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Online;

/// <summary>A room program of the feed's list. Id: zlib's CRC-32 of the file zero-filled to a multiple of 4, what a
/// disc's stamp carries; Version in words ("1.2"); File beside the feed.</summary>
public sealed record RoomProgram(uint Id, string Version, string File, string Sha256);

/// <summary>One disc of a game in the feed's rows: its room program's id, the game's version, the two checksums the
/// disc sends, newest, fine or retired, and (from a list that has it, else null) Body: the md5 of that disc but for
/// its room program, lower-case hex.</summary>
public sealed record RoomRow(uint Id, string Game, uint Data, uint Build, string State, string? Body = null);

/// <summary>A game's discs as the feed's rows name them, oldest first, with the game's name for the player.</summary>
public sealed record RoomGame(uint MatchId, string Title, IReadOnlyList<RoomRow> Rows);

/// <summary>What Run did: how many discs were updated, the games that were not (their names; RefusedFolders: their
/// card folders), and why, for a log. Stopped: the card went away part-way (the journal finishes that disc later).</summary>
public sealed record RoomRun(int Updated, IReadOnlyList<string> Refused, IReadOnlyList<string> Log)
{
    public IReadOnlyList<string> RefusedFolders { get; init; } = [];
    public bool Stopped { get; init; }
    /// <summary>Games whose disc file could not be written now (ReadOnly: its Read-only box; else open in another
    /// program): nothing written, no journal, tried again at the next save (they are not in RefusedFolders).</summary>
    public IReadOnlyList<(string Game, bool ReadOnly)> Blocked { get; init; } = [];
    /// <summary>Nothing was tried: an update cut off earlier still waits to be finished (its file cannot be written).</summary>
    public bool Waiting { get; init; }
    /// <summary>With Stopped: the game whose disc was being written when the card stopped and could not be put back
    /// either ("" when which one is not known). That disc is neither the old one nor the new one until its update is
    /// finished or it is put back; null when no disc was being written or the one that was has been put back, so
    /// every disc is either as it was or fully updated.</summary>
    public string? Unfinished { get; init; }
}

/// <summary>A disc on the card that can take the game's newest room program: its card folder, its name for the
/// player, the row it is now, and the newest row and its program.</summary>
public sealed record RoomUpdate(string Folder, string Title, RoomRow Now, RoomRow Newest, RoomProgram Program);

public static class RoomUpdates
{
    public const string JournalSdPath = "/aether/ROOM.UPD";
    /// <summary>Where ROOM.UPD is set aside, whole, once the file in its disc's place is found to be another disc: it
    /// can never be written there, and left in place it would hold up every other lobby update of the card. Nothing
    /// reads it again; a later one replaces it.</summary>
    public const string AsideSdPath = "/aether/ROOM.OLD";

    static void SetAside(CardFs fs, string why)
    {
        File.Move(fs.Host(JournalSdPath), fs.Host(AsideSdPath), overwrite: true);
        About.AppLog.Write($"lobby update: {why}; ROOM.UPD set aside as ROOM.OLD");
    }

    /// <summary>The Track 01 file of the disc in a card folder ("AetherOnlineGames/Game"), or null.</summary>
    static string? TrackOf(string root, string folder)
    {
        try
        {
            string dir = Path.Combine(root, folder.Replace('/', Path.DirectorySeparatorChar));
            if (!Directory.Exists(dir)) return null;
            foreach (var cue in Directory.EnumerateFiles(dir, "*.cue").Order(StringComparer.OrdinalIgnoreCase))
                if (OnlineIndex.Track1(cue) is string t1 && File.Exists(t1)) return t1;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return null;
    }

    /// <summary>As TrackOf, for whoever may then remove ROOM.UPD or call a disc put back. Folder false: the folder
    /// itself is not there (the only case in which the disc counts as gone from the card). Folder true and no Track:
    /// the folder is there and no .cue in it names a Track 01 that is. Anything the card does not give right now (the
    /// folder's listing, a .cue's text, whether the track is there) is an IOException, never "no disc": ROOM.UPD
    /// removed for that, its disc could never be finished or put back.</summary>
    static (string? Track, bool Folder) TrackOrThrow(string root, string folder)
    {
        string dir = Path.Combine(root, folder.Replace('/', Path.DirectorySeparatorChar));
        List<string> cues;
        try { cues = [.. (CuesForTests.Value is { } list ? list(dir) : Directory.EnumerateFiles(dir, "*.cue")).Order(StringComparer.OrdinalIgnoreCase)]; }
        catch (DirectoryNotFoundException) { return (null, false); }
        foreach (var cue in cues)
        {
            if (OnlineIndex.Track1OrThrow(cue) is not string t1) continue;
            try { File.GetAttributes(t1); return (t1, true); }      // throws for anything but "not found"
            catch (FileNotFoundException) { }
            catch (DirectoryNotFoundException) { }
        }
        return (null, true);
    }

    /// <summary>True for a card folder ROOM.UPD may name: one under the card's online games, no ".." in it, not rooted.
    /// The name comes from a file on the card, so it is checked before any file is looked for under it.</summary>
    static bool Confined(string folder)
    {
        string[] parts = folder.Split('/', '\\');
        return parts.Length >= 2 && parts[0] == OnlineIndex.Folder && !folder.Contains(':') && !parts.Any(p => p == "..");
    }

    /// <summary>The discs on the card that can take their game's newest room program: a good stamp, a row of the
    /// game that is this disc (room program, both checksums, and its body md5 when the row has one), a newest row
    /// with the same game data and another room program, and that program checked and kept (list.RoomPrograms).</summary>
    public static List<RoomUpdate> Find(OnlineGames list, string root)
    {
        var o = new List<RoomUpdate>();
        string online = Path.Combine(root, OnlineIndex.Folder);
        try
        {
            if (!Directory.Exists(online)) return o;
            foreach (var cue in OnlineIndex.Cues(online))
            {
                if (DiscStamp.OfCue(cue) is not { } ids) continue;
                if (list.RoomGames.FirstOrDefault(g => g.MatchId == ids.MatchId) is not { } game) continue;
                // a row with a body md5 is this disc only when the stamp says that body too (cheap, and only ever a
                // reason not to offer: Update computes the body from the whole of Track 01 before it writes)
                var now = game.Rows.FirstOrDefault(r => r.Id == ids.RoomId && r.Data == ids.DataCrc && r.Build == ids.WholeCrc && (r.Body == null || r.Body == ids.BodyMd5));
                var newest = game.Rows.First(r => r.State == "newest");
                if (now == null || now == newest || newest.Data != ids.DataCrc || newest.Id == ids.RoomId) continue;
                if (newest.Body != null && now.Body != null && newest.Body != now.Body) continue;      // another game build: a remake, not a room update
                if (list.RoomPrograms.FirstOrDefault(p => p.Id == newest.Id) is not { } program) continue;
                string folder = (OnlineIndex.Folder + "/" + Path.GetRelativePath(online, Path.GetDirectoryName(cue)!)).Replace(Path.DirectorySeparatorChar, '/');
                o.Add(new RoomUpdate(folder, game.Title, now, newest, program));
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return o;
    }

    /// <summary>The card folder of the disc whose update was cut off and waits to be finished, or null. Reads only.</summary>
    public static string? Pending(string root) =>
        RoomDisc.Pending(Path.Combine(root, JournalSdPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar)));

    /// <summary>True when /aether/ROOM.UPD is there, was read, and is not what a Card Manager wrote there: a wrong
    /// byte in a file of full length, a first line this build does not read, a folder outside the online games. No
    /// disc is written from such a file, and saves, card builds and lobby updates stop at it until the player clears
    /// it (ClearUnreadable). False for a file the card does not give back right now. Reads only.</summary>
    public static bool Unreadable(string root)
    {
        try { return UnreadableOrThrow(Path.Combine(root, JournalSdPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar))); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    static bool UnreadableOrThrow(string journal)
    {
        try { return RoomDisc.PendingOrThrow(journal) is string disc && !Confined(disc); }
        catch (RoomRecordException e) { About.AppLog.Write("lobby update: ROOM.UPD does not read as it was written: " + e.Why); return true; }
    }

    /// <summary>The player's answer "Clear the record": ROOM.UPD removed, when it is still one that cannot be read
    /// (true). False, with the file left as it is, for one that reads, for none, and when the card does not give it
    /// back or take the removal. Never called but on the player's word: the disc the record was of may be part-way,
    /// and is then made again from the game image.</summary>
    public static bool ClearUnreadable(CardFs fs)
    {
        try
        {
            string journal = fs.Host(JournalSdPath);
            fs.Verify();
            if (!UnreadableOrThrow(journal)) return false;
            File.Delete(journal);
            About.AppLog.Write("lobby update: ROOM.UPD could not be read and was cleared on the player's word");
            return !File.Exists(journal);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            About.AppLog.Write("lobby update: ROOM.UPD could not be cleared: " + e.Message);
            return false;
        }
    }

    /// <summary>Tests: RoomDisc.Resume's `wrote` (a card that stops taking writes while an update is finished).</summary>
    internal static readonly AsyncLocal<Action<int>?> ResumeHookForTests = new();

    /// <summary>Tests: the .cue files of a disc's folder (a card that does not list the folder right now throws here).</summary>
    internal static readonly AsyncLocal<Func<string, IEnumerable<string>>?> CuesForTests = new();

    /// <summary>Tests: RoomDisc.PutBack's `wrote` (a card that stops taking writes while a disc is put back).</summary>
    internal static readonly AsyncLocal<Action<int>?> PutBackHookForTests = new();

    /// <summary>What TryPutBack did. Nothing: no disc was part-way (no ROOM.UPD, or one cut while it was written, which
    /// is removed). Done: a disc was put back to the one it was and read back. Failed: a disc is, or may be, still
    /// part-way, with ROOM.UPD kept as it is.</summary>
    public enum PutBackResult { Nothing, Done, Failed }

    /// <summary>The disc of an update that did not finish put back to the one it was before it (RoomDisc.PutBack), and
    /// ROOM.UPD removed. True only when nothing is left part-way afterwards (TryPutBack's Nothing or Done).</summary>
    public static bool PutBackPending(CardFs fs, Action<string>? log = null, bool written = false) => TryPutBack(fs, log, written) != PutBackResult.Failed;

    /// <summary>PutBackPending, saying which: "put back" may be said of a disc only for Done.
    /// `written`: the caller knows a disc was being written, so ROOM.UPD must be there and whole; not finding it so
    /// (a card that has just failed may not show it) is then Failed, never Nothing. Failed, with ROOM.UPD kept as it
    /// is, also when ROOM.UPD is as long as it says and does not read as it was written, the disc is not found (only
    /// ResumePending clears an update whose disc's folder is gone), the file there is not the disc the update was
    /// begun on, the card does not take the writes or give the files back, the disc's file cannot be written now, or
    /// ROOM.UPD keeps no old bytes (an earlier Card Manager's). Never throws; `log`: why it could not be.</summary>
    public static PutBackResult TryPutBack(CardFs fs, Action<string>? log = null, bool written = false)
    {
        try
        {
            string journal = fs.Host(JournalSdPath);
            fs.Verify();            // first: on a card that is gone "no ROOM.UPD" would read as "nothing waits"
            if (!File.Exists(journal))
            {
                if (written) log?.Invoke("the disc could not be put back: ROOM.UPD is not found");
                return written ? PutBackResult.Failed : PutBackResult.Nothing;
            }
            if (RoomDisc.PendingOrThrow(journal) is not string disc)
            {
                if (written) { log?.Invoke("the disc could not be put back: ROOM.UPD does not read as a whole one"); return PutBackResult.Failed; }
                File.Delete(journal);       // shorter than it says: cut while it was written, no sector of the disc was
                return PutBackResult.Nothing;
            }
            if (!Confined(disc)) throw new RoomRecordException("it names a folder outside the online games");
            if (TrackOrThrow(fs.Root, disc).Track is not string track)
            {
                log?.Invoke($"the disc could not be put back: no online disc is found in /{disc}");
                return PutBackResult.Failed;
            }
            Forget(fs, track);
            try { return RoomDisc.PutBack(track, journal, PutBackHookForTests.Value) && !File.Exists(journal) ? PutBackResult.Done : PutBackResult.Failed; }
            // another disc is in its place: nothing to put back there, and nothing waits any more
            catch (RoomDiscNotThisDiscException e) { SetAside(fs, e.Message); log?.Invoke(e.Message); return PutBackResult.Nothing; }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or RoomDiscException)
        {
            log?.Invoke("the disc could not be put back: " + e.Message);
            return PutBackResult.Failed;
        }
    }

    /// <summary>Finishes a cut-off update, before the card's lists are written: what was done, in a sentence, or null
    /// when nothing waited. A journal cut while it was written is removed (the disc is as it was); one whose disc's
    /// folder is no longer on the card is removed too. A folder that is there without a Track 01 keeps the journal
    /// (the line says the game could not be updated). IOException when the card does not give the journal back, does
    /// not list the folder or read its .cue, or does not take the writes: the journal stays.</summary>
    public static string? ResumePending(CardFs fs)
    {
        string journal = fs.Host(JournalSdPath);
        if (!File.Exists(journal)) return null;
        fs.Verify();
        // removed only when it was read and is not a whole journal; a card that does not give it back throws here
        if (RoomDisc.PendingOrThrow(journal) is not string disc) { File.Delete(journal); return null; }
        if (!Confined(disc)) throw new RoomRecordException("it names a folder outside the online games");     // never looked for there; the journal stays
        var (found, folderThere) = TrackOrThrow(fs.Root, disc);
        // its folder is there but shows no Track 01 (renamed by hand, or not shown right now): the journal waits
        if (found == null && folderThere) return RoomUpdateText.Refused(RoomUpdateText.Name(disc));
        if (found is not string track)                              // the folder itself is gone: only then is the journal cleared
        {
            File.Delete(journal);
            return RoomUpdateText.Gone(RoomUpdateText.Name(disc));
        }
        Forget(fs, track);
        try { RoomDisc.Resume(track, journal, ResumeHookForTests.Value); }
        // its file cannot be written now: the journal waits, and the save this is part of goes on without it
        catch (RoomDiscBlockedException e) { return RoomUpdateText.Unfinished(RoomUpdateText.Name(disc), e.ReadOnly); }
        // another disc is in its place: left alone, said once, and the journal no longer waits (the card's other
        // lobby updates go on)
        catch (RoomDiscNotThisDiscException e) { SetAside(fs, e.Message); return RoomUpdateText.Refused(RoomUpdateText.Name(disc)); }
        catch (RoomDiscException) { return RoomUpdateText.Refused(RoomUpdateText.Name(disc)); }
        return RoomUpdateText.Finished(RoomUpdateText.Name(disc));
    }

    /// <summary>The update Find offered, done: the newest room program written into the disc, in place. False: the
    /// disc already has it. RoomDiscException: refused, with why, and nothing written (also when `program` is not the
    /// feed's file, the disc it would give is not the one the newest row names, or the disc's body md5, computed
    /// here from its Track 01, is not the one its row has). A cut-off update of any disc is finished first. The card's lists are the caller's to write afterwards (the disc's Track 01 changed).</summary>
    public static bool Update(CardFs fs, RoomUpdate update, byte[] program) => Update(fs, update, program, null);

    internal static bool Update(CardFs fs, RoomUpdate update, byte[] program, Action<int>? wrote)
    {
        if (AetherFeed.Sha(program) != update.Program.Sha256 || RoomDisc.ProgramId(program) != update.Program.Id || update.Program.Id != update.Newest.Id)
            throw new RoomDiscException("the room program is not the one the feed names (its sha256 or id differs): nothing written");
        fs.Verify();
        if (ResumePending(fs) is string said && File.Exists(fs.Host(JournalSdPath))) throw new RoomDiscException(said + " Nothing written.");
        if (TrackOf(fs.Root, update.Folder) is not string track) throw new RoomDiscException($"no online disc in /{update.Folder}");
        if (RoomDisc.WholeCrcWith(File.ReadAllBytes(track), program) is uint whole && whole != update.Newest.Build)
            throw new RoomDiscException($"/{update.Folder} with this room program would not be the disc the feed names (it would send {whole:X8}, not {update.Newest.Build:X8}): nothing written");
        fs.Verify();
        // once the sectors are in (and while the journal is still there) the md5 ONLINE.MD5 keeps for this Track 01 is
        // forgotten: see Forget
        return RoomDisc.Update(track, program, fs.Host(JournalSdPath), n => { wrote?.Invoke(n); if (n == 0) Forget(fs, track); }, update.Folder,
                               update.Now.Body ?? update.Newest.Body);
    }

    /// <summary>ONLINE.MD5's line of a Track 01 that was changed in place is dropped, so its md5 is read again: the
    /// file keeps its size, and a card's file times go in steps of 2 s, so size and time alone may not show the change.</summary>
    static void Forget(CardFs fs, string track) =>
        OnlineManifest.Forget(fs, "/" + Path.GetRelativePath(fs.Root, track).Replace(Path.DirectorySeparatorChar, '/'));

    /// <summary>Every update Find offers for the card, one after another, then the card's lists written again (each
    /// updated disc's Track 01 changed, so its md5 in ONLINE.MAN and ONLINE.MD5 did). fileOf: a room program's kept
    /// file, or null; progress: the game, which one, of how many. A game that is refused is named and the rest go on;
    /// one whose file cannot be written now (read-only, open elsewhere) is named as that, with nothing written and no
    /// journal; a card that stops taking writes ends the run there (Stopped; a journal finishes that disc later) with
    /// what was done still counted and listed. Nothing is tried while an earlier cut-off update still waits
    /// (Waiting). skip: card folders left alone (discs already refused once).</summary>
    public static RoomRun Run(CardFs fs, OnlineGames list, Func<RoomProgram, byte[]?> fileOf, Action<string, int, int>? progress = null,
                              IReadOnlySet<string>? skip = null) => Run(fs, list, fileOf, progress, skip, null);

    /// <summary>`wrote`: RoomDisc.Update's (tests end an update part-way there).</summary>
    internal static RoomRun Run(CardFs fs, OnlineGames list, Func<RoomProgram, byte[]?> fileOf, Action<string, int, int>? progress,
                                IReadOnlySet<string>? skip, Action<int>? wrote) => Run(fs, list, fileOf, progress, skip, wrote, new string?[1]);

    /// <summary>`writing`: its one cell holds the game whose disc is being written ("": an earlier update being
    /// finished), null while none is: what RunWithSave reads when something unforeseen ends the run.</summary>
    static RoomRun Run(CardFs fs, OnlineGames list, Func<RoomProgram, byte[]?> fileOf, Action<string, int, int>? progress,
                       IReadOnlySet<string>? skip, Action<int>? wrote, string?[] writing)
    {
        var found = Find(list, fs.Root).Where(u => skip == null || !skip.Contains(u.Folder)).ToList();
        var refused = new List<string>();
        var folders = new List<string>();
        var blocked = new List<(string, bool)>();
        var log = new List<string>();
        // an update cut off earlier that still cannot be finished: no other disc is touched until it is (and none is
        // called refused for it)
        if (found.Count > 0 && File.Exists(fs.Host(JournalSdPath)))
        {
            string waits = Pending(fs.Root) is string pendingFolder ? RoomUpdateText.Name(pendingFolder) : "";
            writing[0] = waits;
            try { if (ResumePending(fs) is string said) log.Add(said); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                // the card stopped while that update was being finished: its disc is put back to the old one; when
                // that cannot be either, it still waits, with what is kept for it
                log.Add(e.Message);
                return new RoomRun(0, [], log) { Stopped = true, Unfinished = PutBackPending(fs, log.Add, written: true) ? null : waits };
            }
            writing[0] = null;
            if (File.Exists(fs.Host(JournalSdPath))) return new RoomRun(0, [], log) { Waiting = true };
        }
        int done = 0, i = 0;
        bool stopped = false;
        string? unfinished = null;
        foreach (var u in found)
        {
            progress?.Invoke(u.Title, ++i, found.Count);
            try
            {
                if (fileOf(u.Program) is not { } file) throw new RoomDiscException("its file is not on this computer");
                // -1: what is to be written is on the card; from there to the end the disc is neither old nor new
                if (Update(fs, u, file, n => { if (n == -1) writing[0] = u.Title; wrote?.Invoke(n); })) done++;
                writing[0] = null;
            }
            catch (RoomDiscBlockedException e)
            {
                blocked.Add((u.Title, e.ReadOnly));
                log.Add($"/{u.Folder}: {e.Message}");
            }
            catch (RoomDiscException e)
            {
                refused.Add(u.Title);
                folders.Add(u.Folder);
                log.Add($"/{u.Folder}: {e.Message}");
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                // the card does not take or give back what is written: the rest is left, what is done stays counted
                stopped = true;
                log.Add($"/{u.Folder}: {e.Message}");
                // a disc that was being written is put back to the old one; named as unfinished only when it cannot be
                if (writing[0] is string game && !PutBackPending(fs, log.Add, written: true)) unfinished = game;
                writing[0] = null;
                break;
            }
        }
        if (done > 0)
        {
            try
            {
                OnlineIndex.Write(fs.Root, fs.ConfirmedIdentity, list);
                OnlineManifest.Write(fs.Root, fs.ConfirmedIdentity, rooms: list.RoomGames, bodies: BodyMd5s.Kept());
            }
            catch (OnlineManifestException e) { log.Add($"{OnlineManifest.Name}: {e.Message}"); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { stopped = true; log.Add(e.Message); }
        }
        return new RoomRun(done, refused, log) { RefusedFolders = folders, Blocked = blocked, Stopped = stopped, Unfinished = unfinished };
    }

    /// <summary>Run, as the last step of Save changes (the tick box "Update the lobby on N discs"): never throws. The
    /// player's own changes are saved by then, so a card that goes away part-way stops the lobby updates only
    /// (Stopped; the next Save changes finishes the disc that was cut off), and a disc that cannot take it is named
    /// while the others go on.</summary>
    public static RoomRun RunWithSave(CardFs fs, OnlineGames list, Func<RoomProgram, byte[]?> fileOf, Action<string, int, int>? progress = null,
                                      IReadOnlySet<string>? skip = null) => RunWithSave(fs, list, fileOf, progress, skip, null);

    /// <summary>`wrote`: RoomDisc.Update's (tests end an update part-way there).</summary>
    internal static RoomRun RunWithSave(CardFs fs, OnlineGames list, Func<RoomProgram, byte[]?> fileOf, Action<string, int, int>? progress,
                                        IReadOnlySet<string>? skip, Action<int>? wrote)
    {
        var writing = new string?[1];
        try { return Run(fs, list, fileOf, progress, skip, wrote, writing); }
        catch (Exception e)     // whatever it is: the save above is done and is not to be undone for it
        {
            var log = new List<string> { e.Message };
            string? unfinished = writing[0];
            try { if (unfinished != null && PutBackPending(fs, log.Add, written: true)) unfinished = null; }       // the disc being written: put back
            catch (Exception again) { log.Add(again.Message); }
            return new RoomRun(0, [], log) { Stopped = true, Unfinished = unfinished };
        }
    }

    /// <summary>What a run did, for Save changes' list of what it did: how many were updated, each game that was not,
    /// and that it stopped.</summary>
    public static IEnumerable<string> Lines(RoomRun run)
    {
        if (run.Updated > 0) yield return RoomUpdateText.Done(run.Updated);
        foreach (string game in run.Refused) yield return RoomUpdateText.Refused(game);
        foreach (var (game, readOnly) in run.Blocked) yield return RoomUpdateText.Blocked(game, readOnly);
        if (run.Waiting) yield return RoomUpdateText.Waits;
        if (run.Stopped) yield return RoomUpdateText.Stopped;
    }
}
