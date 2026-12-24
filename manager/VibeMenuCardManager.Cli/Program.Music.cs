// Aether Card Manager (vmcm), GPL-3.0-or-later.
// vmcm music: the menu music onto this PC (downloaded once, resumed where an earlier run stopped, checked against the
// build's pin) and, with a card, onto that card alone. vmcm build takes the music along by itself once it is here.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.Cli;

public static partial class Program
{
    const string MusicUsage =
        "       vmcm music [<card-root>] [--allow-fixed]   download the menu music to this PC (once; a stopped download goes on\n" +
        "                                         from where it was) and, with a card, add it to that card; build takes it along\n";

    static int MusicVerb(string[] a, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        bool allowFixed = a.Contains("--allow-fixed");
        var rest = a.Skip(1).Where(x => x != "--allow-fixed").ToList();
        if (rest.Count > 1 || rest.Any(x => x.StartsWith("--", StringComparison.Ordinal))) { err.Write(Usage); return 2; }
        if (MusicManifest.Current is not { } m) { err.WriteLine("this build pins no menu music (a developer's build): nothing to download"); return 1; }
        CardTarget? target = null;
        if (rest.Count == 1)
        {
            target = Guard(rest[0], allowFixed, systemVolumes, err, out int rc);
            if (target == null) return rc;
            if (!Directory.Exists(Path.Combine(target.Root, CardPaths.Folder))) { err.WriteLine(MusicText.NoAether); return 1; }
        }
        var cache = MusicCache.Default;
        string app = AppContext.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, '/');
        var model = new MusicModel(m, cache, () => new HttpClient())
        {
            Elsewhere = [Path.Combine(app, "release", MusicManifest.FileName), Path.Combine(app + ".old", "release", MusicManifest.FileName)],
        };
        long told = -1;
        object gate = new();
        model.Changed += () =>
        {
            lock (gate)
            {
                long step = model.Step == MusicStep.Downloading ? model.Done * 20 / Math.Max(1, model.Total) : -2 - (long)model.Step;
                if (step == told || model.Step is MusicStep.Ready or MusicStep.Failed or MusicStep.Idle) return;
                told = step;
                o.WriteLine(model.Line);
            }
        };
        string? path = model.EnsureAsync(target?.Root).GetAwaiter().GetResult();
        if (path == null) { err.WriteLine(model.Line); return 1; }
        m = model.Manifest;                                              // main's, when it had a newer music version
        o.WriteLine(MusicText.OnPc);
        if (target == null) return 0;
        if (MusicCard.Has(target.Root, m.File, cache)) { o.WriteLine(MusicText.OnCard); return 0; }
        try
        {
            foreach (var w in MusicCard.Add(target.Root, path, m.File, cache, target.Volume.Identity)) err.WriteLine("warning: " + w);
            o.WriteLine(MusicText.Added);
            return 0;
        }
        catch (MusicException e) { err.WriteLine(e.Message); return 1; }
    }
}
