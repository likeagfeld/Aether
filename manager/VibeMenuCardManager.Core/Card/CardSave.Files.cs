// Aether Card Manager, GPL-3.0-or-later.
// Save changes: the files in /aether that hold the player's choices, and the rebuilt game list.
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave
{
    void WriteRestoredFiles()
    {
        // menu.bin must never be written back, even if it is in here
        foreach (var (cardPath, data) in load.PendingRestoreRawFiles)
        {
            if (cardPath.Equals("/menu.bin", StringComparison.OrdinalIgnoreCase)) continue;
            CheckCardAndCancel();
            string? dir = cardPath.LastIndexOf('/') is int i and > 0 ? cardPath[..i] : null;
            if (dir != null) MakeFolder(dir);        // a new card may not have the save's folder yet
            WriteTracked(cardPath, data);
            Say($"RESTORED: {cardPath}");
        }
    }

    void WriteCheats()
    {
        if (CardEdits.ChangedCheatKeys(load).Count > 0)
        {
            if (load.CheatRecords == null) throw new IOException(About.AppLog.Say($"the card's cheats could not be read, so they cannot be changed", $"/aether/CHEATS.PAK does not read ({load.CheatError}): its cheats are read only"));
            if (load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
                throw new IOException("a restore of the cheats is waiting: save it first, then edit the cheats");
            CheckCardAndCancel();
            // the console's own editor may have saved since: never write over that
            var now = Formats.CheatPak.ReadCardCopy(Path.Combine(fs.Root, "aether"));
            if (!(now ?? []).AsSpan().SequenceEqual(load.CheatPakBytes ?? []))
                throw new IOException("the cheats changed on the card since it was opened (the console's cheat editor?): refresh the card, then edit the cheats again");
            var recs = new Dictionary<string, Formats.CheatRecord>(load.CheatRecords);
            foreach (var (k, r) in load.CheatEdits) recs[k] = r;
            uint pakDate = load.CheatPakBytes != null ? Formats.CommonHeader.Unpack(load.CheatPakBytes).BuildDate : Formats.CheatPak.PakDate;
            WriteTracked("/aether/CHEATS.PAK", Formats.CheatPak.Write(recs, pakDate));
            _report.Steps.Add("cheats");
        }
    }

    void WriteFavoritesAndRecent()
    {
        CheckCardAndCancel();
        var favPaths = load.Rows.Where(r => !r.Removed && r.Favorite).Select(r => Map(r.Path)).Distinct();
        WriteTracked("/aether/FAVS.TXT", PathList.Write(favPaths, PathList.FavsMax));
        _report.Steps.Add("favorites");
        // moved games stay in Recently played
        if (load.RecentPaths.Any(p => Map(p) != p))
        {
            WriteTracked("/aether/RECENT.TXT", PathList.Write(load.RecentPaths.Select(Map), PathList.RecentMax));
            _report.Steps.Add("recently played");
        }
    }

    void WritePerGameOptions()
    {
        // keep the section's other keys, which belong to the menu
        string perGame = load.PerGameText;
        foreach (var row in load.Rows.Where(r => !r.Removed && r.GameIdIni != "" && r.Loader != r.OriginalLoader))
        {
            var g = PerGameIni.Get(perGame, row.GameIdIni) ?? new PerGameEntry { Id = row.GameIdIni };
            g.Loader = row.Loader;
            perGame = PerGameIni.Put(perGame, g);
        }
        foreach (var id in CardEdits.ChangedPerGame(load))
        {
            var e = load.PerGameEdits[id];
            var g = PerGameIni.Get(perGame, id) ?? new PerGameEntry { Id = id };
            (g.Saves, g.Slot, g.Cheats, g.Igr) = (e.Saves, e.Slot, e.Cheats, e.Igr);
            perGame = PerGameIni.Put(perGame, g);
        }
        if (Encoding.ASCII.GetByteCount(perGame) > PerGameIni.MaxBytes)
            throw new IOException(About.AppLog.Say($"too many games have their own settings for the card to hold: nothing was written for the loader changes", $"PERGAME.INI would be over {PerGameIni.MaxBytes} B: nothing was written for the loader changes"));
        WriteTracked("/aether/PERGAME.INI", Encoding.ASCII.GetBytes(perGame));
        _report.Steps.Add("per-game options");
    }

    void WriteThemes()
    {
        foreach (var th in load.PendingThemes)
        {
            CheckCardAndCancel();
            string dir = "/aether/THEMES/" + th.Name;
            if (!fs.Absent(dir)) throw new IOException($"a theme called {th.Name} is already on the card: give the new one another name");
            MakeFolder(dir);
            WriteTracked(dir + "/BG.BIN", th.BgBin);
            WriteTracked(dir + "/THEME.INI", th.ThemeIni);
            _report.Steps.Add($"THEME: {th.Name}");
        }
    }

    void WriteSettings()
    {
        if (CardEdits.SettingsChanged(load))
        {
            CheckCardAndCancel();
            // merge into the file as it is now: the console may have saved since the card was opened
            string now = File.Exists(fs.Host("/aether/SETTINGS.INI")) ? Encoding.Latin1.GetString(File.ReadAllBytes(fs.Host("/aether/SETTINGS.INI"))) : "";
            if (now != load.SettingsText && !Formats.MenuSettings.Parse(now).SameAs(load.Settings))
                throw new IOException("the menu's settings changed on the card since it was opened: refresh the card, then change them again");
            string merged;
            try { merged = load.SettingsEdit!.Merge(now); }
            catch (Formats.FormatException e) { throw new IOException(e.Message, e); }
            WriteTracked("/aether/SETTINGS.INI", Encoding.Latin1.GetBytes(merged));
            _report.Steps.Add("settings");
        }
    }

    /// <summary>The list of imported general saves, put right where an older Card Manager wrote it. When that can't be done, the
    /// list stays as it is: it must not stop the player's other changes.</summary>
    void WriteGeneralList()
    {
        CheckCardAndCancel();
        int undoBefore = _undo.Count;
        try
        {
            if (GeneralList.WithMissingIds(fs) is not byte[] list) return;
            WriteTracked(GeneralList.ListPath, list);
            About.AppLog.Write($"Save changes: {GeneralList.ListPath}: ids added for saves an older version imported");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException && e is not CardChangedException)
        {
            for (; _undo.Count > undoBefore; _undo.RemoveAt(_undo.Count - 1))
            {
                fs.Verify();                           // another card may be in the reader by now
                _undo[^1]();
            }
            About.AppLog.Write($"Save changes: {GeneralList.ListPath} left as it is: {e.Message}");
        }
    }

    void WriteEditsAndRebuild()
    {
        CheckCardAndCancel();
        // a rename that was cut off can leave two .cue files of one disc: write one line for both
        var matchOverrides = CardEdits.MatchOverrides(load).GroupBy(kv => Map(kv.Key)).ToDictionary(g => g.Key, g => g.First().Value);
        var discSets = Formats.DiscSetOverrides.Remap(load.DiscSets, Map);
        string userEditText = Formats.UserEdits.Write(load.UserEdits) + Formats.MatchOverrides.Write(matchOverrides) +
                              Formats.DiscSetOverrides.Write(discSets);
        if (Encoding.UTF8.GetByteCount(userEditText) > Formats.UserEdits.CombinedMaxBytes)
            throw new IOException(About.AppLog.Say($"too many game edits for the card to hold: nothing was written for the game detail, match and disc set changes", $"USEREDIT.INI would be over {Formats.UserEdits.CombinedMaxBytes} B: nothing was written for the metadata/match/disc set changes"));
        WriteTracked("/aether/USEREDIT.INI", Encoding.UTF8.GetBytes(userEditText));
        _report.Steps.Add("game edits");

        CheckCardAndCancel();
        meter?.Step("Rebuilding Aether's game list and covers", 0);
        var overrides = load.Rows.Where(r => !r.Removed).GroupBy(r => Map(r.Path))
                            .ToDictionary(g => g.Key, g => g.Select(r => r.TitleOverride).FirstOrDefault(o => o != "") ?? "");
        var rb = CardRebuilder.Run(load.Root, date, load.GamesDbBytes, load.ArtPak, overrides, load.UserEdits, matchOverrides, coverPack,
                                   discSets.Count > 0 ? discSets : null);
        WriteTracked("/aether/GAMES.DB", rb.GamesDb);
        token.ThrowIfCancellationRequested();
        WriteTracked("/aether/LIBRARY.IDX", rb.LibraryIdx);
        token.ThrowIfCancellationRequested();
        WriteTracked("/aether/ART.PAK", rb.ArtPak);
        _report.Steps.Add("game list and covers rebuilt");
    }
}
