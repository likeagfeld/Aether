// Aether Card Manager, GPL-3.0-or-later.
// Save changes: what Aether Online needs on the card, and the room program in its discs.

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave
{
    void FinishCutOffRoomUpdate()
    {
        // first of all: until a cut-off update is finished its disc reads as no online disc and would lose its place
        fs.Verify();
        string? unfinishedGame = (load.PendingRoomUpdate ?? Online.RoomUpdates.Pending(fs.Root)) is string unfinishedIn ? Online.RoomUpdateText.Name(unfinishedIn) : null;
        if (load.SkipLobby)
        {
            if (File.Exists(fs.Host(Online.RoomUpdates.JournalSdPath)))
            {
                // a line only when a disc really was put back: a file cut while it was written touched none
                var back = Online.RoomUpdates.TryPutBack(fs, why => About.AppLog.Write("lobby update: " + why));
                if (back != Online.RoomUpdates.PutBackResult.Failed) load.PendingRoomUpdate = null;
                if (back == Online.RoomUpdates.PutBackResult.Done) _report.Steps.Add(Online.RoomUpdateText.PutBack(unfinishedGame));
                else if (back == Online.RoomUpdates.PutBackResult.Failed) _report.Steps.Add(Online.RoomUpdateText.StillUnfinished(unfinishedGame));
            }
        }
        else
            try { if (Online.RoomUpdates.ResumePending(fs) is string resumed) _report.Steps.Add(resumed); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException && e is not CardChangedException)
            {
                // put back to the old disc, and nothing else is written; if that fails too, the journal stays for the next try
                bool back = Online.RoomUpdates.PutBackPending(fs, why => About.AppLog.Write("lobby update: " + why), written: true);
                if (back) load.PendingRoomUpdate = null;
                string said = back ? Online.RoomUpdateText.CardStopped : Online.RoomUpdateText.CutOffFailed;
                throw new ApplyStoppedException(About.AppLog.Say($"Save changes stopped: {said}", $"Save changes stopped: {said} ({e.Message})"), e)
                { LobbyStop = Online.RoomUpdateText.StoppedLine(0, back ? null : unfinishedGame ?? "") };
            }
    }

    void WriteDiagnosticsDisc()
    {
        token.ThrowIfCancellationRequested();
        _report.Steps.AddRange(Online.DiagnosticsDisc.Ensure(fs, (diagnostics ?? Online.DiagnosticsDisc.Current)(), WriteTracked));
    }

    void WriteOnlineIndex()
    {
        CheckCardAndCancel();
        if (OnlineIndex.Build(fs.Root, onlineGames) is byte[] online)
        {
            WriteTracked(OnlineIndex.SdPath, online);
            _report.Steps.Add("online games list");
        }
        else if (!fs.Absent(OnlineIndex.SdPath))
        {
            string host = fs.Host(OnlineIndex.SdPath);
            byte[] prev = File.ReadAllBytes(host);
            fs.Delete(OnlineIndex.SdPath);
            UndoFile(host, prev);
            _report.Steps.Add("online games list removed (no online games)");
        }
    }

    void WriteOnlineManifest()
    {
        byte[]? man = null;
        string? manRefused = null;
        // ONLINE.MD5: only new or changed Track 01s are read. It is kept whatever the save
        // does, and failing to write it fails nothing
        var md5s = OnlineManifest.LoadCache(fs);
        try { man = OnlineManifest.Build(fs.Root, DateTime.UtcNow, cache: md5s, rooms: onlineGames?.RoomGames, bodies: Online.BodyMd5s.Kept()); }
        catch (OnlineManifestException e) { manRefused = e.Message; }
        // before ONLINE.MD5 is written, so the md5s read here are kept; onlineman.py keeps an older file by the same rule
        bool keep = man == null && !fs.Absent(OnlineManifest.SdPath) &&
                    OnlineManifest.Describes(fs.Root, fs.ReadAll(OnlineManifest.SdPath), md5s);
        try { OnlineManifest.SaveCache(fs, md5s); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { About.AppLog.Write($"Save changes: {OnlineManifest.CacheName} not written: {e.Message}"); }
        if (man != null)
        {
            // unchanged but for its time: left as it is
            if (!OnlineManifest.Same(fs.Absent(OnlineManifest.SdPath) ? null : fs.ReadAll(OnlineManifest.SdPath), man))
            {
                WriteTracked(OnlineManifest.SdPath, man);
                About.AppLog.Write("Save changes: " + OnlineManifest.Name + " written");
            }
        }
        else
        {
            if (!keep && !fs.Absent(OnlineManifest.SdPath))
            {
                string host = fs.Host(OnlineManifest.SdPath);
                byte[] prev = File.ReadAllBytes(host);
                fs.Delete(OnlineManifest.SdPath);
                UndoFile(host, prev);
                if (manRefused == null) About.AppLog.Write("Save changes: " + OnlineManifest.Name + " removed (no switchboard discs)");
            }
            if (manRefused != null) About.AppLog.Write($"Save changes: {OnlineManifest.Name} not written: {manRefused}");
        }
    }

    void UpdateLobbies()
    {
        // last: everything above is saved and stays saved whatever happens here
        if (CardEditSession.LobbyToUpdate(load) > 0 && onlineGames != null && roomFile != null)
        {
            meter?.Step("Updating the lobby on the card's online discs", 0, canCancel: false);
            _report.Lobby = Online.RoomUpdates.RunWithSave(fs, onlineGames, roomFile, (game, i, n) =>
            {
                string line = Online.RoomUpdateText.Progress(game, i, n);
                progress?.Invoke(line);
                meter?.Item(line);
            }, load.LobbyRefused);
            _report.Steps.AddRange(Online.RoomUpdates.Lines(_report.Lobby));
            foreach (string rawLine in _report.Lobby.Log) About.AppLog.Write("lobby update: " + rawLine);       // the raw errors: the log only
        }
    }
}
