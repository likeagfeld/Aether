// Aether Card Manager, GPL-3.0-or-later.
// One run of CardPipeline, a function a step: the checks, the build on this PC, the install, and the files written after it.
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Card;

sealed class CardPipelineRun(string card, PipelineOptions options, uint date, string? confirmedIdentity, string? stamp,
                             IReadOnlyList<CardMigration>? migrations, ProgressMeter? meter, CancellationToken cancel, Func<string, long> freeSpace)
{
    public PipelineReport Run()
    {
        string? versionBefore = InstalledVersion();
        var mode = options.Mode ?? MenuImage.Mode(card) ?? MenuMode.Main;      // an update keeps the card's way of starting
        CheckRelease();
        var folderState = CardFolderMigration.Detect(card);
        if (folderState == CardFolderState.Both) throw new InstallException(CardFolderMigration.BothMessage(card));
        var build = BuildFiles(folderState == CardFolderState.Old ? CardPaths.OldFolder : CardPaths.Folder);
        string stage = Path.Combine(Path.GetTempPath(), "vmcm-build-" + Guid.NewGuid().ToString("N"));
        try
        {
            CardBuilder.WriteTo(stage, build);
            var sources = CheckedSources(stage, mode);
            if (cancel.IsCancellationRequested) throw new InstallException("cancelled: nothing was written");
            string cardName = folderState == CardFolderState.Old ? Backup.CardBackup.CardFolderName(CardTarget.Inspect(card)) : "";
            var folder = CardFolderMigration.Migrate(card, confirmedIdentity, cardName, DateTime.UtcNow);
            var install = Install(sources, folder);
            // After the install and never undoing it: a failure here is only a warning, and the next build writes the file again.
            WriteDiagnosticsDisc(install);
            WriteAdapterTool(install);
            var online = WriteOnlineList(install);
            WriteOnlineManifest();
            return new PipelineReport(build, install, CardMigrations.Run(card, versionBefore, ReleaseVersion(), migrations), folder, online);
        }
        finally
        {
            try { Directory.Delete(stage, recursive: true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }

    /// <summary>The version on the card before the update, for the steps after the install.</summary>
    string? InstalledVersion()
    {
        string? image = MenuImage.Active(card) is string active ? Path.Combine(card, active.Replace('/', Path.DirectorySeparatorChar)) : null;
        return image != null && ReleaseAssembler.BuildOf(image).Build is string build ? Update.AppVersion.Parse(build) : null;
    }

    string ReleaseVersion() =>
        ReleaseAssembler.BuildOf(ReleaseFile("autoboot.iso")).Build is string build ? Update.AppVersion.Parse(build) ?? About.Credits.Version : About.Credits.Version;

    string ReleaseFile(string name) => Path.Combine(options.Release, name);

    string? OptionalReleaseFile(string name) => File.Exists(ReleaseFile(name)) ? ReleaseFile(name) : null;

    void CheckRelease()
    {
        var missing = CardPipeline.CheckRelease(options.Release, options.Compat);
        if (missing.Count > 0) throw new InstallException($"the release folder {options.Release} is missing: {string.Join(", ", missing)}");
        // an old release's menu reads /vibemenu, which this moves away
        if (Disc.SystemIdReader.ReadImage(ReleaseFile("autoboot.iso")) is not { } header || !header.Title.StartsWith("AETHER", StringComparison.Ordinal))
            throw new InstallException($"{ReleaseFile("autoboot.iso")} is not an Aether menu image; nothing was written");
    }

    /// <param name="folderNow">The menu's folder on the card as it is before this run.</param>
    BuildResult BuildFiles(string folderNow)
    {
        // the pack gives a matched game without a cover the same one the window shows
        string? packPath = options.CoverPack ?? (File.Exists(Art.CoverPack.DefaultPath()) ? Art.CoverPack.DefaultPath() : null);
        using var pack = packPath != null ? Art.CoverPack.Open(packPath) : null;
        // the player's own entries go into the release's newer GAMES.DB, or they would be lost
        string editsFile = Path.Combine(card, folderNow, "USEREDIT.INI");
        string editsText = File.Exists(editsFile) ? File.ReadAllText(editsFile, System.Text.Encoding.UTF8) : "";
        var edits = UserEdits.Parse(editsText);
        var forcedKeys = Formats.MatchOverrides.Parse(editsText);
        var discSets = Formats.DiscSetOverrides.Parse(editsText);
        meter?.Step("Reading the card and building Aether's game list and covers", 0, canCancel: true);
        var build = CardBuilder.Build(card, date, CardPipeline.BuildOptionsFor(options) with
        {
            CoverPack = pack, ForcedKeys = forcedKeys.Count > 0 ? forcedKeys : null, DiscSets = discSets.Count > 0 ? discSets : null,
        });
        if (edits.Count > 0)
        {
            var db = GamesDb.Read(build.GamesDb);
            var genres = UserEdits.ApplyAll(db.Records, db.Genres, edits);
            build = build with { GamesDb = GamesDb.Write(db.Records, genres, db.Aliases, db.BuildDate) };
        }
        if (build.Report["check_errors"] is System.Text.Json.Nodes.JsonObject { Count: > 0 } errs)
            throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new game list failed its checks, nothing was installed", $"the built files failed their checks, nothing was installed: {errs.ToJsonString()}"));
        return build;
    }

    /// <summary>What to install, checked before any write: is there room, and is nothing in use elsewhere.</summary>
    InstallSources CheckedSources(string stage, MenuMode mode)
    {
        var themes = Directory.Exists(ReleaseFile("THEMES"))
            ? Directory.GetDirectories(ReleaseFile("THEMES")).Where(d => File.Exists(Path.Combine(d, "THEME.INI"))).ToDictionary(d => Path.GetFileName(d)!, d => d)
            : new Dictionary<string, string>();
        var sources = new InstallSources(ReleaseFile("autoboot.iso"), ReleaseFile("LAUNCHER.BIN"), stage, ReleaseFile("VRTILES.BIN"),
            OptionalReleaseFile("LOADBG.BIN"), OptionalReleaseFile("BGM.MUS"), themes,
            OptionalReleaseFile("CHEATS.PAK"), mode, options.RestoreOtherMenu, options.MenuBin, options.MenuBinSha256);
        meter?.Step("Checking free space and files", 0, canCancel: true);
        sources = Music.MusicCard.ForInstall(sources, card, freeSpace(card));   // the menu music from this PC, when the card has none
        var problems = Installer.PreCheck(card, sources, freeSpace(card));
        if (problems.Count > 0) throw new InstallException("Nothing was written. " + string.Join(" ", problems));
        return sources;
    }

    /// <summary>Installs. When that fails after the old folder was moved, moves the folder back.</summary>
    InstallReport Install(InstallSources sources, FolderMigrationReport folder)
    {
        try { return Installer.Install(card, sources, stamp, confirmedIdentity, meter, cancel); }
        catch (Exception e) when (folder.Moved)
        {
            string back = e.Message.Contains("rollback incomplete", StringComparison.Ordinal)
                ? $"/{CardPaths.Folder} left in place (the stranded files above are named there)" : MoveFolderBack();
            throw new InstallException($"{e.Message}; {back}; the PC backup of /{CardPaths.OldFolder} is " +
                                       $"{folder.BackupDir}. Run Update card again", e);
        }
    }

    /// <summary>Moves /aether back after a failed install, but only while the card still starts the old menu and only on
    /// the confirmed drive; else the message says that it stays.</summary>
    string MoveFolderBack()
    {
        try { CardFolderMigration.VerifyVolume(card, confirmedIdentity); }
        catch (CardChangedException e) { return $"/{CardPaths.Folder} NOT moved back: {e.Message}"; }
        string iso = Path.Combine(card, "autoboot.iso");
        if (!(File.Exists(iso) && Disc.SystemIdReader.ReadImage(iso) is { } header && header.Title.StartsWith("VIBEMENU", StringComparison.Ordinal)))
            return $"/{CardPaths.Folder} left in place (the card no longer starts the older menu)";
        if (CardFolderMigration.Detect(card) != CardFolderState.New) return global::VibeMenuCardManager.Core.About.AppLog.Say($"/{CardPaths.Folder} not moved back", $"/{CardPaths.Folder} not moved back (state now {CardFolderMigration.Detect(card)})");
        try
        {
            Directory.Move(Path.Combine(card, CardPaths.Folder), Path.Combine(card, CardPaths.OldFolder));
            return $"/{CardPaths.Folder} moved back to /{CardPaths.OldFolder}";
        }
        catch (Exception m) when (m is IOException or UnauthorizedAccessException)
        {
            return $"/{CardPaths.Folder} could NOT be moved back to /{CardPaths.OldFolder} ({m.Message})";
        }
    }

    void WriteDiagnosticsDisc(InstallReport install)
    {
        try { Online.DiagnosticsDisc.Ensure(new Saves.CardFs(card, confirmedIdentity), (options.Diagnostics ?? Online.DiagnosticsDisc.Current)()); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
        { install.Warnings.Add($"{Online.DiagnosticsDisc.Name} was not written ({e.Message}): the next build puts it on the card"); }
    }

    void WriteAdapterTool(InstallReport install)
    {
        try { Online.AdapterToolDisc.Ensure(new Saves.CardFs(card, confirmedIdentity), Online.AdapterToolDisc.Current()); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
        { install.Warnings.Add($"{Online.AdapterToolDisc.Name} was not written ({e.Message}): the next build puts it on the card"); }
    }

    List<string> WriteOnlineList(InstallReport install)
    {
        try { return OnlineIndex.Write(card, confirmedIdentity, options.OnlineGames); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
        { install.Warnings.Add($"the Online games list was not written ({e.Message}): the menu's Online rooms list no games until the next update"); }
        return [];
    }

    /// <summary>The manifest that lab mode reads.</summary>
    void WriteOnlineManifest()
    {
        try { OnlineManifest.Write(card, confirmedIdentity, rooms: options.OnlineGames?.RoomGames, bodies: Online.BodyMd5s.Kept()); }
        catch (Exception e) when (e is OnlineManifestException or IOException or UnauthorizedAccessException or CardChangedException)
        { About.AppLog.Write($"Card build: {OnlineManifest.SdPath} was not written: {e.Message}"); }
    }
}
