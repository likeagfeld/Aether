// Aether Card Manager, GPL-3.0-or-later.
// Two things in Core/Online/Setup change something outside the Card Manager and are called by nothing today:
// RouterProbe.MapAsync adds a forward to the player's router (with no end time), and LeftoverTunnel.CleanUp ends
// processes. This test reads the program's own sources and fails when a call to either appears anywhere that is not
// listed below. A call site belongs in that list only when it runs because the player clicked something that says
// what it does; add it there with the name of that button.
namespace VibeMenuCardManager.Tests.Online.Setup;

public class PlayerActionOnlyTests
{
    /// <summary>Source files (relative to manager/, with '/') that may call them, each with the player's action.</summary>
    static readonly Dictionary<string, string> Allowed = new(StringComparer.Ordinal)
    {
    };

    static readonly string[] Calls = [".MapAsync(", "LeftoverTunnel.CleanUp("];
    /// <summary>The files that define them (CleanUp() calls its own overload there).</summary>
    static readonly string[] Own = ["VibeMenuCardManager.Core/Online/Setup/RouterProbe.cs", "VibeMenuCardManager.Core/Online/Setup/LeftoverTunnel.cs"];

    static string Manager()
    {
        for (var d = new DirectoryInfo(AppContext.BaseDirectory); d != null; d = d.Parent)
            if (Directory.Exists(Path.Combine(d.FullName, "VibeMenuCardManager.Core")) && Directory.Exists(Path.Combine(d.FullName, "VibeMenuCardManager.UI")))
                return d.FullName;
        throw new InvalidOperationException("the manager folder was not found above " + AppContext.BaseDirectory);
    }

    [Fact]
    public void A_router_forward_and_the_ending_of_leftover_processes_are_called_only_from_a_listed_player_action()
    {
        string manager = Manager();
        var hits = new List<string>();
        int files = 0;
        foreach (string project in new[] { "VibeMenuCardManager.Core", "VibeMenuCardManager.UI", "VibeMenuCardManager.Cli" })
            foreach (string file in Directory.EnumerateFiles(Path.Combine(manager, project), "*.cs", SearchOption.AllDirectories))
            {
                string rel = Path.GetRelativePath(manager, file).Replace(Path.DirectorySeparatorChar, '/');
                if (rel.Contains("/bin/") || rel.Contains("/obj/")) continue;
                files++;
                if (Own.Contains(rel) || Allowed.ContainsKey(rel)) continue;
                int n = 0;
                foreach (string line in File.ReadLines(file))
                {
                    n++;
                    if (Calls.Any(c => line.Contains(c, StringComparison.Ordinal))) hits.Add($"{rel}:{n}");
                }
            }
        Assert.True(files > 100, $"only {files} source files were read: the scan is not looking at the program");
        Assert.True(hits.Count == 0, "called outside a listed player action (see the top of this file): " + string.Join(", ", hits));
        foreach (string own in Own) Assert.True(File.Exists(Path.Combine(manager, own)), own + " is gone: this test guards nothing");
    }
}
