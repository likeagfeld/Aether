// Aether Card Manager (vmcm), GPL-3.0-or-later.
// vmcm make-online: Aether Online Lite's disc for another drive or for burning, for players without the Card Manager's
// window. The games list is R11's live feed (AetherFeed), the copy kept in the app-data folder when offline (the same
// patches, sha256 checks and kept copies as the app); only its Lite games (OnlineLite). The player's image (a .cue, .iso
// or .ccd, or a folder searched as "Find it on this PC" does) is checked against each game (OnlinePatcher.Check / Survey:
// vanilla Redump or TOSEC only) and each match made with OnlinePatcher.MakeToFolderAsync into <out>/<Title> (Aether)/
// (made and checked in a work folder, then copied with every file checked). Writes only to --out.
// vmcm lite-updates: the Lite discs in a folder and their updates (OnlineLiteUpdates); --apply remakes them.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Cli;

public static partial class Program
{
    const string MakeOnlineUsage = "usage: vmcm make-online <image.cue|.iso|.ccd|folder> --out <folder> [--single-bin] [--game <disc|title>] [--dry-run]\n";

    internal sealed record MakeOnlineArgs(string Source, string Out, bool SingleBin, string? Game, bool DryRun)
    {
        /// <summary>The verb's arguments in any order; null when they do not read (one image or folder, --out required).</summary>
        public static MakeOnlineArgs? Parse(string[] a)
        {
            if (a.Length == 0 || a[0] != "make-online") return null;
            string? src = null, outDir = null, game = null;
            bool single = false, dry = false;
            for (int i = 1; i < a.Length; i++)
            {
                switch (a[i])
                {
                    case "--out" when i + 1 < a.Length: outDir = a[++i]; break;
                    case "--game" when i + 1 < a.Length: game = a[++i]; break;
                    case "--single-bin": single = true; break;
                    case "--dry-run": dry = true; break;
                    default:
                        if (a[i].StartsWith("--", StringComparison.Ordinal) || src != null) return null;
                        src = a[i];
                        break;
                }
            }
            return src != null && outDir != null ? new MakeOnlineArgs(src, outDir, single, game, dry) : null;
        }
    }

    /// <summary>A game named by --game: its disc code, title, display name or the name it is made under (any case).</summary>
    static bool Named(OnlineGame g, string q) =>
        new[] { g.Disc, g.Title, g.DisplayName, g.Name, g.Folder, OnlineNames.For(g), OnlineNames.For(g).Replace(" (Aether)", "", StringComparison.Ordinal) }
            .Any(n => n != null && n.Equals(q.Trim(), StringComparison.OrdinalIgnoreCase));

    static string LiteNames(IEnumerable<OnlineGame> games) =>
        string.Join(", ", games.Where(OnlineLite.Is).Select(OnlineNames.For)) is { Length: > 0 } n ? n : "none yet";

    /// <summary>R11's live feed, else the kept copy (AetherFeed.LoadAsync, as the app loads it), said in one line.</summary>
    static OnlineGames LoadList(HttpClient http, string data, TextWriter o)
    {
        var list = AetherFeed.LoadAsync(http, data).GetAwaiter().GetResult();
        o.WriteLine(list.Origin switch
        {
            "fetched" => "Games list: the live feed.",
            "cache" => "Games list: the copy kept from the last check (the feed could not be reached).",
            _ => "Games list: none (the feed could not be reached and no copy is kept).",
        });
        return list;
    }

    /// <param name="list">tests: the games list (null: R11's live feed, else the kept copy).</param>
    /// <param name="handler">tests: the feed's HTTP (null: the network).</param>
    /// <param name="covers">tests: where the covers come from (null: the bundled pack).</param>
    internal static int MakeOnlineVerb(string[] args, TextWriter o, TextWriter err, OnlineGames? list, HttpMessageHandler? handler,
                                       LiteCovers? covers = null)
    {
        if (MakeOnlineArgs.Parse(args) is not { } a) { err.Write(MakeOnlineUsage); return 2; }
        using var http = handler != null ? new HttpClient(handler, disposeHandler: false) : new HttpClient();
        string data = Core.Backup.AppDataDir.Get();
        list ??= LoadList(http, data, o);
        var all = list.Games.Where(g => g.Patches.Count > 0).ToList();
        var games = all.Where(OnlineLite.Is).ToList();
        if (a.Game is string q)
        {
            if (all.Where(g => Named(g, q)).FirstOrDefault(g => !OnlineLite.Is(g)) is { } other)
            {
                err.WriteLine($"{OnlineNames.For(other)} does not play from a plain disc yet (Aether Online Lite): make it on your Aether card " +
                              $"instead. Lite games: {LiteNames(all)}.");
                return 1;
            }
            games = games.Where(g => Named(g, q)).ToList();
            if (games.Count == 0)
            {
                err.WriteLine($"No game on the Aether Online list is called {q}. The list has: " +
                              string.Join(", ", all.Select(g => $"{g.Disc ?? g.Folder} ({OnlineNames.For(g)})")));
                return 1;
            }
        }

        var found = new List<OnlineSourceFound>();
        if (Directory.Exists(a.Source))
        {
            OnlineSurvey s;
            try { s = OnlinePatcher.Survey(new OnlineGames { Games = games, Origin = list.Origin }, a.Source); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { err.WriteLine($"{a.Source}: {e.Message}"); return 1; }
            found.AddRange(s.Found);
            foreach (var (g, note) in s.Notes) err.WriteLine($"{OnlineNames.For(g)}: {note}");
            if (found.Count == 0 && OnlinePatcher.Find(new OnlineGames { Games = [.. all.Except(games)], Origin = list.Origin }, a.Source)
                                                 .FirstOrDefault() is { } notLite)
            {
                err.WriteLine($"{Path.GetFileName(notLite.Source)} is {OnlineNames.For(notLite.Game)}, which does not play from a plain disc yet " +
                              $"(Aether Online Lite): make it on your Aether card instead. Lite games: {LiteNames(all)}.");
                return 1;
            }
            if (found.Count == 0) { err.WriteLine($"No image in {a.Source} is one an Aether Online disc is made from."); return 1; }
        }
        else if (File.Exists(a.Source))
        {
            var why = new List<string>();
            foreach (var g in games)
            {
                var (f, message) = OnlinePatcher.Check(g, a.Source);
                if (f != null) found.Add(f); else why.Add(message);
            }
            if (found.Count == 0 && all.Except(games).FirstOrDefault(g => OnlinePatcher.Check(g, a.Source).Found != null) is { } notLite)
            {
                err.WriteLine($"{Path.GetFileName(a.Source)} is {OnlineNames.For(notLite)}, which does not play from a plain disc yet (Aether Online " +
                              $"Lite): make it on your Aether card instead. Lite games: {LiteNames(all)}.");
                return 1;
            }
            if (found.Count == 0)
            {
                // one game asked for (or on the list): its own reason; else the reason of a game the image is (its product code)
                err.WriteLine(why.Count == 1 ? why[0] : why.FirstOrDefault(m => !m.StartsWith("This is another disc", StringComparison.Ordinal))
                                                      ?? $"{Path.GetFileName(a.Source)} is not the retail image of any game on the Aether Online list.");
                return 1;
            }
        }
        else { err.WriteLine($"{a.Source}: no such file or folder"); return 1; }

        int failed = 0;
        foreach (var f in found)
        {
            string name = OnlineNames.Unique(OnlineNames.For(f.Game), OnlinePatcher.FolderNames(a.Out));
            if (a.DryRun)
            {
                o.WriteLine($"Would make {name} in {Path.Combine(a.Out, name)}{(a.SingleBin ? " (one .bin)" : "")}, from {f.Source} ({f.Label}).");
                continue;
            }
            o.WriteLine($"Making {OnlineNames.For(f.Game)} from {f.Source} ({f.Label})...");
            try
            {
                using var pack = Core.Art.CoverPack.OpenDefault();
                var from = covers ?? new LiteCovers(Core.Formats.BuiltInDb.Load(), pack);
                var made = OnlinePatcher.MakeToFolderAsync(http, f, a.Out, a.SingleBin, PatchSources.Feed(data), covers: from).GetAwaiter().GetResult();
                // what is said of the disc is read from the disc, never from the games list
                var back = OnlinePatcher.ReadBack(made, from.For(f.Game));
                o.WriteLine($"Made {OnlineNames.For(f.Game)}: {made.Cue}");
                o.WriteLine(back.Cover ? $"  Track 01 read back: md5 {back.Written}. It holds the game's cover; without it the md5 is {back.AsListed}, the games list's."
                                       : $"  Track 01 read back: md5 {back.Written}{(f.Game.TargetMd5 != null ? ", the games list's" : "")}.");
            }
            catch (Exception e) when (e is OnlinePatchException or IOException or UnauthorizedAccessException)
            {
                err.WriteLine($"{OnlineNames.For(f.Game)} was not made: {e.Message}");
                failed++;
            }
        }
        return failed == 0 ? 0 : 1;
    }

    const string LiteUpdatesUsage = "usage: vmcm lite-updates <folder> [--apply --image <image|folder>]\n";

    /// <summary>vmcm lite-updates: the Lite discs in a folder (OnlineLiteUpdates.Find) and their updates; --apply remakes
    /// each from the user's vanilla image (--image: the image, or a folder holding it) and swaps it in, checked.</summary>
    internal static int LiteUpdatesVerb(string[] args, TextWriter o, TextWriter err, OnlineGames? list, HttpMessageHandler? handler)
    {
        string? folder = null, image = null;
        bool apply = false, bad = args.Length == 0 || args[0] != "lite-updates";
        for (int i = 1; i < args.Length && !bad; i++)
        {
            switch (args[i])
            {
                case "--apply": apply = true; break;
                case "--image" when i + 1 < args.Length: image = args[++i]; break;
                default:
                    if (args[i].StartsWith("--", StringComparison.Ordinal) || folder != null) bad = true;
                    else folder = args[i];
                    break;
            }
        }
        if (bad || folder == null || apply != (image != null)) { err.Write(LiteUpdatesUsage); return 2; }
        if (!Directory.Exists(folder)) { err.WriteLine($"{folder}: no such folder"); return 1; }
        using var http = handler != null ? new HttpClient(handler, disposeHandler: false) : new HttpClient();
        string data = Core.Backup.AppDataDir.Get();
        list ??= LoadList(http, data, o);
        List<LiteDisc> discs;
        try { discs = OnlineLiteUpdates.Find(list, folder); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { err.WriteLine($"{folder}: {e.Message}"); return 1; }
        if (discs.Count == 0) { o.WriteLine($"No Aether Online disc on the games list is in {folder}."); return 0; }
        int failed = 0;
        foreach (var d in discs)
        {
            if (d.Update == null) { o.WriteLine($"{d.Folder}: up to date ({d.Game.Version})"); continue; }
            o.WriteLine($"{d.Folder}: {d.Update.Text}");
            if (!apply) continue;
            OnlineSourceFound? found;
            string why;
            if (Directory.Exists(image))
            {
                var s = OnlinePatcher.Survey(new OnlineGames { Games = [d.Game], Origin = list.Origin }, image!);
                found = s.Found.FirstOrDefault();
                why = s.Notes.TryGetValue(d.Game, out var n) ? n : $"no image in {image} is the retail disc it is made from";
            }
            else (found, why) = OnlinePatcher.Check(d.Game, image!);
            if (found == null) { err.WriteLine($"{d.Folder} was not updated: {why}"); failed++; continue; }
            try
            {
                using var pack = Core.Art.CoverPack.OpenDefault();
                var saved = OnlineLiteUpdates.UpdateAsync(http, d, found, PatchSources.Feed(data),
                                                          covers: new LiteCovers(Core.Formats.BuiltInDb.Load(), pack)).GetAwaiter().GetResult();
                o.WriteLine($"Updated {saved.Folder} to {d.Game.Version}.");
            }
            catch (Exception e) when (e is OnlinePatchException or IOException or UnauthorizedAccessException)
            {
                err.WriteLine($"{d.Folder} was not updated: {e.Message}");
                failed++;
            }
        }
        return failed == 0 ? 0 : 1;
    }
}
