// Aether Card Manager, GPL-3.0-or-later.
// What an older version kept, and how this one takes it over. Every version keeps its settings, PC backups and online
// setup in the per-user app-data folder and nothing beside the program, so a newer version in a new folder finds them
// by itself; "Import settings from an older version" is for a folder that is somewhere else (the folder before the
// rename, a copy from another PC). The 0.2 settings file below has exactly the fields 0.2 wrote (tag v0.2).
using System.Text.Json;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Backup;

public class OlderVersionTests
{
    const string Settings02 = """{"TreePaneWidth":310,"DetailsPaneWidth":402,"CheckForUpdates":false,"Theme":"Light","ChdmanPath":"D:\\tools\\chdman.exe"}""";
    static readonly string Defaults = JsonSerializer.Serialize(new UiSettings());

    /// <summary>An app-data folder as 0.2 left it: settings, a PC backup, the DreamPi's known host, and files that are
    /// no customisation (a log, a cached list).</summary>
    static string AppData02(string @base, string name = AppDataDir.Name)
    {
        string d = Path.Combine(@base, name);
        Directory.CreateDirectory(Path.Combine(d, "Backups", "card-1234"));
        File.WriteAllText(Path.Combine(d, "ui-settings.json"), Settings02);
        File.WriteAllText(Path.Combine(d, "Backups", "card-1234", "20261130-101500.zip"), "a backup");
        File.WriteAllText(Path.Combine(d, "known-hosts.json"), """{"192.168.1.20:22":"key"}""");
        File.WriteAllText(Path.Combine(d, "update.log"), "a log");
        File.WriteAllText(Path.Combine(d, "aether_feed.json"), "{}");
        return d;
    }

    [Fact]
    public void A_newer_version_reads_the_settings_and_backups_0_2_left_in_app_data_by_itself()
    {
        using var t = new TempCard();
        string data = AppData02(t.Dir);
        Assert.Equal(data, AppDataDir.Resolve(t.Dir));
        UiSettings.PathOverrideForTests = Path.Combine(data, "ui-settings.json");
        try
        {
            var s = UiSettings.Load();
            Assert.Equal((310d, 402d, false, "Light", @"D:\tools\chdman.exe"), (s.TreePaneWidth, s.DetailsPaneWidth, s.CheckForUpdates, s.Theme, s.ChdmanPath));
            Assert.False(s.OnlineAutoStart);                                   // what 0.2 did not have yet is at its default
            s.OnlineTunnelCom = "COM3";
            s.Save();
            s = UiSettings.Load();
            Assert.Equal((310d, false, "Light", "COM3"), (s.TreePaneWidth, s.CheckForUpdates, s.Theme, s.OnlineTunnelCom));
        }
        finally { UiSettings.PathOverrideForTests = null; }
        Assert.True(File.Exists(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip")));
    }

    [Fact]
    public void The_folder_from_before_the_rename_is_taken_over_at_the_first_start()
    {
        using var t = new TempCard();
        AppData02(t.Dir, AppDataDir.OldName);
        string data = AppDataDir.Resolve(t.Dir);
        Assert.Equal(Path.Combine(t.Dir, AppDataDir.Name), data);
        Assert.Equal(Settings02, File.ReadAllText(Path.Combine(data, "ui-settings.json")));
        Assert.True(File.Exists(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip")));
    }

    [Fact]
    public void Import_copies_only_the_customisations_into_an_empty_app_data_folder_and_says_what()
    {
        using var t = new TempCard();
        string src = AppData02(Path.Combine(t.Dir, "other pc")), data = Path.Combine(t.Dir, "now");
        var r = OlderVersion.Import(src, data, Defaults);
        Assert.Equal(Settings02, File.ReadAllText(Path.Combine(data, "ui-settings.json")));
        Assert.Equal("a backup", File.ReadAllText(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip")));
        Assert.True(File.Exists(Path.Combine(data, "known-hosts.json")));
        Assert.False(File.Exists(Path.Combine(data, "update.log")));            // no customisation: not copied
        Assert.False(File.Exists(Path.Combine(data, "aether_feed.json")));
        Assert.Equal(["Backups/card-1234/20261130-101500.zip", "known-hosts.json", "ui-settings.json"], r.Imported.Order(StringComparer.Ordinal));
        Assert.Empty(r.Kept);
        Assert.Contains("Imported from " + src, r.Text);
        Assert.Contains("your settings", r.Text);
        Assert.Contains("1 backup file", r.Text);
    }

    [Fact]
    public void Import_never_replaces_a_setting_chosen_here_or_a_newer_file()
    {
        using var t = new TempCard();
        string src = AppData02(Path.Combine(t.Dir, "other pc")), data = Path.Combine(t.Dir, "now");
        Directory.CreateDirectory(Path.Combine(data, "Backups", "card-1234"));
        // here: a theme chosen (Dark is not the default null), widths never set, updates left at the default
        File.WriteAllText(Path.Combine(data, "ui-settings.json"), JsonSerializer.Serialize(new UiSettings { Theme = "Dark", OnlineTunnelCom = "COM7" }));
        File.WriteAllText(Path.Combine(data, "known-hosts.json"), "newer here");
        File.SetLastWriteTimeUtc(Path.Combine(src, "known-hosts.json"), DateTime.UtcNow.AddDays(-3));
        File.WriteAllText(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip"), "older here");
        File.SetLastWriteTimeUtc(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip"), DateTime.UtcNow.AddDays(-3));

        var r = OlderVersion.Import(src, data, Defaults);
        var s = JsonSerializer.Deserialize<UiSettings>(File.ReadAllText(Path.Combine(data, "ui-settings.json")))!;
        Assert.Equal(("Dark", "COM7"), (s.Theme, s.OnlineTunnelCom));           // chosen here: kept
        Assert.Equal((310d, 402d, false, @"D:\tools\chdman.exe"), (s.TreePaneWidth, s.DetailsPaneWidth, s.CheckForUpdates, s.ChdmanPath));   // still at the default here: taken
        Assert.Equal("newer here", File.ReadAllText(Path.Combine(data, "known-hosts.json")));
        Assert.Equal("a backup", File.ReadAllText(Path.Combine(data, "Backups", "card-1234", "20261130-101500.zip")));   // the older copy here gave way
        Assert.Contains("known-hosts.json", r.Kept);
        Assert.Contains("ui-settings.json", r.Imported);
        Assert.Contains("kept as it is here", r.Text);

        var again = OlderVersion.Import(src, data, Defaults);                    // a second time: nothing left to take
        Assert.Empty(again.Imported);
        Assert.Contains("Nothing new", again.Text);
    }

    [Fact]
    public void A_program_folder_holds_nothing_to_import_and_the_message_says_where_the_settings_are()
    {
        using var t = new TempCard();
        string app = Path.Combine(t.Dir, "AetherCardManager-0.2"), data = Path.Combine(t.Dir, "now");
        Directory.CreateDirectory(Path.Combine(app, "release"));
        File.WriteAllText(Path.Combine(app, "AetherCardManager.dll"), "x");
        File.WriteAllText(Path.Combine(app, "my disc.cue"), "mine");
        var r = OlderVersion.Import(app, data, Defaults);
        Assert.Empty(r.Imported);
        Assert.False(Directory.Exists(data) && Directory.EnumerateFileSystemEntries(data).Any());
        Assert.Contains("keeps nothing of yours in its own folder", r.Text);
        Assert.Contains(data, r.Text);
        Assert.Contains("on the card", r.Text);

        string empty = Path.Combine(t.Dir, "empty");
        Directory.CreateDirectory(empty);
        Assert.Contains("No Card Manager settings were found in " + empty, OlderVersion.Import(empty, data, Defaults).Text);
        Assert.Contains("already uses", OlderVersion.Import(data, data, Defaults).Text);
    }

    [Fact]
    public void A_folder_that_holds_the_app_data_folder_is_looked_into()
    {
        using var t = new TempCard();
        string copy = Path.Combine(t.Dir, "Roaming copy"), data = Path.Combine(t.Dir, "now");
        AppData02(copy, AppDataDir.OldName);
        var r = OlderVersion.Import(copy, data, Defaults);
        Assert.Contains("ui-settings.json", r.Imported);
        Assert.Contains(Path.Combine(copy, AppDataDir.OldName), r.Text);
    }

    [Fact]
    public void Find_names_the_folder_from_before_the_rename_when_both_are_there()
    {
        using var t = new TempCard();
        string app = Path.Combine(t.Dir, "apps", "AetherCardManager");
        Directory.CreateDirectory(app);
        string now = AppData02(t.Dir, AppDataDir.Name);                          // the folder in use holds the player's own things: never named
        Assert.Empty(OlderVersion.Find(app, now));
        string old = AppData02(t.Dir, AppDataDir.OldName);                       // both there: the start-up move does not happen
        Assert.Equal([old], OlderVersion.Find(app, now));
        Directory.CreateDirectory(Path.Combine(t.Dir, "apps", "AetherCardManager-0.2", "release"));   // an old program folder: nothing in it
        Assert.Equal([old], OlderVersion.Find(app, now));
    }
}
