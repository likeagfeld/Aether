// Aether Card Manager, GPL-3.0-or-later.
// The main window: the menu music, which is downloaded once per PC (Core/Music) and then put on every card.
using Avalonia.Controls;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer the music window without a dialog: (model, card, offer) to (accepted, path).</summary>
    public Func<MusicModel, string?, bool, Task<(bool Accepted, string? Path)>>? MusicUi;
    /// <summary>Tests: the download's time limits and retries.</summary>
    public Core.Update.AppUpdate.DownloadOptions? MusicDownloadOptionsForTests;
    /// <summary>Tests: the model of the last music step.</summary>
    public MusicModel? LastMusicModel { get; private set; }

    MusicModel NewMusicModel(MusicManifest m, MusicCache cache, string card)
    {
        string app = AppContext.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, '/');
        // a copy left in an older version's own folder is taken, not downloaded again
        return LastMusicModel = new MusicModel(m, cache, UpdateHttp, d => d == card && FreeBytesForTests is long f ? f : MusicDownload.Free(d), MusicDownloadOptionsForTests)
        {
            Elsewhere = [Path.Combine(app, "release", MusicManifest.FileName), Path.Combine(app + ".old", "release", MusicManifest.FileName)],
        };
    }

    sealed class MusicNote(Action done) : IDisposable
    {
        public void Dispose() => done();
    }

    /// <summary>Offers and downloads the music while a card is prepared. Disposing the result adds, after the build's own
    /// message, why the card has no music yet.</summary>
    async Task<IDisposable?> MenuMusicStep(string root)
    {
        if (MusicManifest.Current is not { } m) return null;
        var cache = MusicCache.Default;
        var started = DateTime.UtcNow;
        string? why = null;
        string card = MusicCard.FileOn(root);
        bool known = File.Exists(card) && new FileInfo(card).Length == m.File.Size && cache.KnownOnCard(card, m.File);
        if (!known && cache.Find(m.File) == null)
        {
            var model = NewMusicModel(m, cache, root);
            // a copy on the card or from an older version is checked and taken without a question
            Status.Text = MusicText.Checking;
            string? path = await model.TakeAsync(root);
            if (path == null)
            {
                if (cache.Wanted == false) return null;                  // the player said "Not now": only Menu settings offers it from then on
                bool accepted;
                (accepted, path) = await (MusicUi ?? ((mo, c, o) => MusicWindow.Run(this, mo, c, o)))(model, root, cache.Wanted != true);
                if (!accepted) { cache.Wanted = false; return null; }
                m = model.Manifest;                                      // the online list's, when it had a newer music version
                if (path != null) cache.Wanted = true;
                else if (model.Problem == MusicText.Cancelled) { cache.Wanted = null; why = model.Problem; }   // asked again next time
                else { cache.Wanted = true; why = model.Problem; }                                              // tried again next time without a question
            }
        }
        return new MusicNote(() =>
        {
            MusicCard.NoteInstalled(root, started);
            // on this PC but still not on the card after a good build: the card had no room for it
            if (why == null && cache.Find(m.File) != null && !(File.Exists(card) && new FileInfo(card).Length == m.File.Size)) why = MusicText.NoRoomForItOnCard;
            if (why != null && !string.IsNullOrEmpty(Status.Text) && !Status.Text.StartsWith("Build failed", StringComparison.Ordinal))
                Status.Text += " " + MusicText.Without(why);
        });
    }

    /// <summary>The "Menu music" row in Menu settings; null in a build that names no music.</summary>
    public static MusicRow? MusicSettingsRow()
    {
        if (MusicManifest.Current is not { } m) return null;
        var row = new MusicRow();
        row.Bind(new MusicModel(m, MusicCache.Default, () => new HttpClient()));
        row.Add = async () =>
        {
            if ((TopLevel.GetTopLevel(row) as Window)?.Owner is MainWindow main) await main.AddMenuMusic(row);
        };
        return row;
    }

    /// <summary>Downloads the music when this PC has none yet, then puts it alone onto the open card after the card's own
    /// question. `view` is the row that shows the progress.</summary>
    public async Task AddMenuMusic(MusicRow? view = null)
    {
        void Say(string line) { Status.Text = line; view?.Say(line); }
        if (MusicManifest.Current is not { } m) return;
        if (IsBusy) return;
        if (Load is not { Root: not "" } l) { Say(MusicText.NoCard); return; }
        var cache = MusicCache.Default;
        string root = l.Root;
        if (!Directory.Exists(Path.Combine(root, CardPaths.Folder))) { Say(MusicText.NoAether); return; }
        if (await Task.Run(() => MusicCard.Has(root, m.File, cache))) { Say(MusicText.OnCard); return; }
        string? path = cache.Find(m.File);
        if (path == null)
        {
            var model = NewMusicModel(m, cache, root);
            view?.Bind(model);
            cache.Wanted = true;
            path = await model.EnsureAsync(root);
            if (path == null) { Say(model.Line); return; }
            m = model.Manifest;                                          // the online list's, when it had a newer music version
        }
        if (Target(out _) is not CardTarget target) { view?.Say(Status.Text ?? ""); return; }
        string? refused = await CardWriteGuard.Check(this, target, MusicText.AddToCard, ["/" + MusicManifest.CardPath], Ask);
        if (refused != null) { Say(refused); return; }
        if (target.Volume.Identity is not string identity) { Say($"{root}: its volume could not be resolved, nothing was written."); return; }
        Busy(true);
        Say(MusicText.CopyingToCard + "...");
        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        CancelButton.IsEnabled = CancelButton.IsVisible = true;
        var meter = Meter();
        try
        {
            var warnings = await Task.Run(() => MusicCard.Add(root, path, m.File, cache, identity, meter, token, d => FreeBytesForTests ?? MusicDownload.Free(d)));
            Say(MusicText.Added + (warnings.Count > 0 ? " " + string.Join("; ", warnings) : ""));
        }
        catch (MusicException e) { Say(e.Message); }
        finally
        {
            Busy(false);
            EndWork();
            _cts?.Dispose();
            _cts = null;
        }
    }
}
