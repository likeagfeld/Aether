// Aether Card Manager, GPL-3.0-or-later.
// Save changes: the files in /aether that hold the player's choices, and the rebuilt game list.
using System.Text;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave
{
    void WriteRestoredFiles()
    {
        // menu.bin is never restored, even if it got in here (Backup.CardRestore doesn't queue it either)
        foreach (var (cardPath, data) in load.PendingRestoreRawFiles)
        {
            if (cardPath.Equals("/menu.bin", StringComparison.OrdinalIgnoreCase)) continue;
            CheckCardAndCancel();
            string? dir = cardPath.LastIndexOf('/') is int i and > 0 ? cardPath[..i] : null;
            if (dir != null) fs.MkDir(dir);        // a restored save's folder may not exist yet (a fresh card)
            WriteTracked(cardPath, data);
            Say($"RESTORED: {cardPath}");
        }
    }

    void WriteCheats()
    {
        if (CardEditSession.ChangedCheatKeys(load).Count > 0)
        {
            if (load.CheatRecords == null) throw new IOException(About.AppLog.Say($"the card's cheats could not be read, so they cannot be changed", $"/aether/CHEATS.PAK does not read ({load.CheatError}): its cheats are read only"));
            if (load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
                throw new IOException("a restore of the cheats is waiting: save it first, then edit the cheats");
            CheckCardAndCancel();
            // the console's own editor may have saved since the card was opened: never write over its edits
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
        // a change keeps the section's other keys (the menu's title, saves, slot, cheats, in-game reset choices)
        string perGame = load.PerGameText;
        foreach (var row in load.Rows.Where(r => !r.Removed && r.GameIdIni != "" && r.Loader != r.OriginalLoader))
        {
            var g = PerGameIni.Get(perGame, row.GameIdIni) ?? new PerGameEntry { Id = row.GameIdIni };
            g.Loader = row.Loader;
            perGame = PerGameIni.Put(perGame, g);
        }
        foreach (var id in CardEditSession.ChangedPerGame(load))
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
            fs.MkDir(dir);
            _undo.Add(() => { try { if (!Directory.EnumerateFileSystemEntries(fs.Host(dir)).Any()) Directory.Delete(fs.Host(dir)); } catch (IOException) { } });
            WriteTracked(dir + "/BG.BIN", th.BgBin);
            WriteTracked(dir + "/THEME.INI", th.ThemeIni);
            _report.Steps.Add($"THEME: {th.Name}");
        }
    }

    void WriteSettings()
    {
        if (CardEditSession.SettingsChanged(load))
        {
            CheckCardAndCancel();
            // the menu's own merge, over the file as it is now on the card (the console may have saved since)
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

    void WriteEditsAndRebuild()
    {
        CheckCardAndCancel();
        // two rows can be one disc on a card cut part-way through a rename (its old and new .cue): one line each
        var matchOverrides = CardEditSession.MatchOverrides(load).GroupBy(kv => Map(kv.Key)).ToDictionary(g => g.Key, g => g.First().Value);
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
