// Aether Card Manager, GPL-3.0-or-later.
// Puts a release folder together from a checkout's build outputs, and refuses a menu older than the checkout's sources.
using System.Security.Cryptography;
using System.Text.Json;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Card;

public sealed class ReleaseException(string message) : Exception(message);

public sealed record AssembledRelease(string Dir, IReadOnlyList<(string File, string From, string Sha256)> Files, string Title,
                                      string Build, IReadOnlyList<string> Warnings);

public static partial class ReleaseAssembler
{
    [System.Text.RegularExpressions.GeneratedRegex(CardPaths.BuildWord + @" [0-9]+\.[0-9]+[0-9A-Za-z.]* ([0-9a-f]{7,40})[^\x00\s]*(?: [0-9]{4}-[0-9]{2}-[0-9]{2})?(?: beta[1-9][0-9]?(?![0-9A-Za-z]))?")]
    private static partial System.Text.RegularExpressions.Regex BuildRe();   // a numbered beta's " beta<N>" is part of the build

    /// <summary>The build text and commit in a menu image; null when there are none.</summary>
    public static (string? Build, string? Commit) BuildOf(string iso)
    {
        var buf = new byte[4 << 20];
        int n;
        using (var f = File.OpenRead(iso)) n = f.Read(buf, 0, buf.Length);
        var m = BuildRe().Match(System.Text.Encoding.Latin1.GetString(buf, 0, n));
        return m.Success ? (m.Value, m.Groups[1].Value) : (null, null);
    }

    static (int Rc, string Out) Git(string repo, params string[] args)
    {
        var psi = new System.Diagnostics.ProcessStartInfo("git", ["-C", repo, .. args])
            { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        try
        {
            using var p = System.Diagnostics.Process.Start(psi)!;
            string o = p.StandardOutput.ReadToEnd();
            p.StandardError.ReadToEnd();
            p.WaitForExit();
            return (p.ExitCode, o.Trim());
        }
        catch (System.ComponentModel.Win32Exception) { return (-1, "git is not installed"); }
    }

    /// <summary>Why the menu is older than the newest commit to its sources, or cannot be checked; null when it is up to
    /// date.</summary>
    public static string? Staleness(string repo, string? build, string? commit)
    {
        if (commit == null) return $"the menu image names no build commit ({build ?? "no Aether build string"}), so its age cannot be checked";
        var (rc, newest) = Git(repo, "log", "-1", "--format=%h %cs %s", "--", "menu", "contract/SPEC.md");
        if (rc != 0 || newest == "") return $"{repo} is not a git checkout with menu/ history ({newest}), so the age of {build} cannot be checked";
        string nsha = newest.Split(' ')[0];
        var (rc2, _) = Git(repo, "cat-file", "-e", commit + "^{commit}");
        if (rc2 != 0) return $"the menu was built from {commit} ({build}), which this checkout does not have, so its age cannot be checked; the newest commit touching menu/ or contract/SPEC.md is {newest}";
        var (rc3, _) = Git(repo, "merge-base", "--is-ancestor", nsha, commit);
        if (rc3 == 0) return null;
        var (_, behind) = Git(repo, "rev-list", "--count", $"{commit}..{nsha}", "--", "menu", "contract/SPEC.md");
        return $"the menu is {build}, built before {newest} ({behind} newer commits touch menu/ or contract/SPEC.md)";
    }

    /// <param name="releaseDir">The menu's build outputs; null means build/release in the checkout.</param>
    /// <param name="allowStale">Takes an older menu too, with a warning.</param>
    public static AssembledRelease Assemble(string repo, string outDir, string? releaseDir = null, bool allowStale = false)
    {
        repo = Path.GetFullPath(repo);
        string rel = Path.GetFullPath(releaseDir ?? Path.Combine(repo, "build", "release"));
        string R(params string[] p) => Path.Combine([repo, .. p]);
        string? First(params string[] c) => c.FirstOrDefault(File.Exists);

        var plan = new List<(string To, string? From, bool Required)>
        {
            ("autoboot.iso", First(Path.Combine(rel, "autoboot.iso")), true),
            ("LAUNCHER.BIN", First(Path.Combine(rel, "LAUNCHER.BIN")), true),
            ("VRTILES.BIN", First(Path.Combine(rel, "VRTILES.BIN"), R("menu", "app", "assets", "VRTILES.BIN")), true),
            ("LOADBG.BIN", First(Path.Combine(rel, "LOADBG.BIN"), R("menu", "app", "assets", "LOADBG.BIN")), false),
            ("BGM.MUS", First(Path.Combine(rel, "BGM.MUS")), false),
            ("GAMES.DB", First(R("build", "db", "GAMES.DB")), true),
            ("jp_titles.json", First(R("build", "db", "jp_titles.json")), true),
            ("compat/loader_compat.json", First(R("tools", "data", "compat", "loader_compat.json")), true),
            ("compat/save_tools.json", First(R("tools", "data", "compat", "save_tools.json")), true),
            ("compat/controller_compat.json", First(R("tools", "data", "compat", "controller_compat.json")), true),
            ("CHEATS.PAK", First(Path.Combine(rel, "CHEATS.PAK"), R("tools", "data", "cheats", "CHEATS.PAK")), false),
        };
        var missing = plan.Where(p => p.Required && p.From == null).Select(p => p.To).ToList();
        if (missing.Count > 0)
            throw new ReleaseException($"the checkout at {repo} is missing {string.Join(", ", missing)} " +
                                       "(build the menu with tools/m3_release.sh, or pass --from the folder holding its outputs)");

        // check the inputs before writing anything
        var iso = plan[0].From!;
        var sid = SystemIdReader.ReadImage(iso);
        if (sid == null || !CardPaths.IsMenuTitle(sid.Title))
            throw new ReleaseException($"{iso} is not an Aether image ({(sid == null ? "no Saturn System ID" : "title " + sid.Title)})");
        var (build, commit) = BuildOf(iso);
        var warnings = new List<string>();
        if (Staleness(repo, build, commit) is string stale)
        {
            if (!allowStale)
                throw new ReleaseException($"refusing to package a stale menu: {stale}. Rebuild build/release with tools/m3_release.sh " +
                                           "(or pass --from the folder of a current build), or add --allow-stale to package it anyway");
            warnings.Add("STALE MENU: " + stale);
        }
        foreach (var (to, from, _) in plan)
            if (from != null && !Path.GetFullPath(from).StartsWith(rel + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            {
                string rf = Path.GetRelativePath(repo, from).Replace('\\', '/');
                if (to is not ("GAMES.DB" or "jp_titles.json" or "CHEATS.PAK") && !to.StartsWith("compat/", StringComparison.Ordinal))
                    warnings.Add($"{to} is not in {rel}: taken from {rf} (the current tree, not necessarily the build of {build ?? "the packaged menu"})");
            }
        try { LauncherHeader.Parse(File.ReadAllBytes(plan[1].From!)); }
        catch (Exception e) when (e is System.FormatException or Formats.FormatException) { throw new ReleaseException($"{plan[1].From}: not a launcher image ({e.Message})"); }
        try { GamesDb.Read(File.ReadAllBytes(plan[5].From!)); }
        catch (Formats.FormatException e) { throw new ReleaseException($"{plan[5].From}: {e.Message}"); }
        if (plan[10].From is string cheats)
            try { CheatPak.Read(File.ReadAllBytes(cheats)); }
            catch (Formats.FormatException e) { throw new ReleaseException($"{cheats}: {e.Message}"); }
        foreach (var j in new[] { 6, 7, 8, 9 })
        {
            try
            {
                using var d = JsonDocument.Parse(File.ReadAllText(plan[j].From!));
                if (j == 6 && d.RootElement.ValueKind != JsonValueKind.Object) throw new JsonException("not an object of key -> title");
            }
            catch (JsonException e) { throw new ReleaseException($"{plan[j].From}: {e.Message}"); }
        }

        outDir = Path.GetFullPath(outDir);
        if (Directory.Exists(outDir) && Directory.EnumerateFileSystemEntries(outDir).Any())
            throw new ReleaseException($"{outDir} is not empty: assemble into a new folder");
        Directory.CreateDirectory(Path.Combine(outDir, "compat"));
        var files = new List<(string, string, string)>();
        void Put(string to, string from)
        {
            string dst = Path.Combine(outDir, to.Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
            File.Copy(from, dst);
            string rf = Path.GetRelativePath(repo, from).Replace('\\', '/');
            files.Add((to, rf.StartsWith("..", StringComparison.Ordinal) ? from : rf, Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(dst)))));
        }
        foreach (var (to, from, _) in plan) if (from != null) Put(to, from);
        string themes = Path.Combine(rel, "THEMES");
        if (Directory.Exists(themes))
            foreach (var t in Directory.GetDirectories(themes).Order(StringComparer.Ordinal))
            {
                if (!File.Exists(Path.Combine(t, "THEME.INI"))) continue;
                foreach (var f in Directory.GetFiles(t).Order(StringComparer.Ordinal))
                    Put($"THEMES/{Path.GetFileName(t)}/{Path.GetFileName(f)}", f);
            }

        File.WriteAllText(Path.Combine(outDir, "SOURCES.txt"),
            "# Aether release folder for Aether Card Manager (vmcm assemble-release): SHA-256, file, source\n" +
            $"# menu: {build ?? "no build string"}\n" +
            string.Concat(warnings.Select(w => "# warning: " + w + "\n")) +
            string.Concat(files.Select(f => $"{f.Item3} {f.Item1} <- {f.Item2}\n")));
        var missingNow = CardPipeline.CheckRelease(outDir, compat: true);
        if (missingNow.Count > 0) throw new ReleaseException($"assembled, but {outDir} is missing {string.Join(", ", missingNow)}");
        return new AssembledRelease(outDir, files, sid.Title.Trim(), build ?? "no build string", warnings);
    }
}
