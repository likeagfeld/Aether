// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.MAN (OnlineManifest, tools/omsat/onlineman.py's port): the card's switchboard discs for R11's lab mode.
// CliParityTests.Online_man_is_byte_identical_to_omsats holds the two writers to the same bytes.
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Card;

public class OnlineManifestTests
{
    static readonly DateTime Now = new(2026, 12, 4, 17, 23, 32, DateTimeKind.Utc);

    static string NewCard(TempCard t)
    {
        Directory.CreateDirectory(Path.Combine(t.Dir, "aether"));
        return t.Dir;
    }

    static string Online(string card, string folder) => Path.Combine(card, OnlineIndex.Folder, folder);
    static string T1(string folder, string stem) => Path.Combine(folder, stem + " SWITCHBOARD (Track 01).bin");
    static string Md5(string p) => Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(p)));

    /// <summary>A schema-2 games.json: (disc, match id, track01_md5, track01_md5_aether or null).</summary>
    internal static SwitchboardManifest Games(params (string Disc, string Id, string Md5, string? Aether)[] discs) =>
        SwitchboardManifest.Parse(JsonSerializer.Serialize(new
        {
            schema = 2,
            discs = discs.Select(d => new { disc = d.Disc, match_id = d.Id, track01_md5 = d.Md5, track01_md5_aether = d.Aether }),
        }))!;

    static JsonElement Parsed(string card, SwitchboardManifest g) =>
        JsonDocument.Parse(OnlineManifest.Build(card, Now, g, "0.3-abc1234", "6218c4e")!).RootElement;

    [Fact]
    public void A_disc_both_fronts_make_alike_does_not_vote()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string link = Online(card, "Link Test"), bomb = Online(card, "Saturn Bomberman");
        OnlineDiscFixture.Make(link, "SBLINK", 0x4C4E4B54, "LINK TEST");
        OnlineDiscFixture.Make(bomb, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        string l = Md5(T1(link, "SBLINK")), b = Md5(T1(bomb, "SBBOMB")), z = new string('0', 32);
        string Front(SwitchboardManifest g) => Parsed(card, g).GetProperty("front").GetString()!;
        Assert.Equal("aether", Front(Games(("SBLINK", "4C4E4B54", l, l), ("SBBOMB", "885D2558", z, b))));
        Assert.Equal("switchboard", Front(Games(("SBLINK", "4C4E4B54", l, l), ("SBBOMB", "885D2558", b, z))));
        Assert.Equal("switchboard", Front(Games(("SBLINK", "4C4E4B54", l, l))));                 // only discs alike in both
        Assert.Equal("aether", Front(Games(("SBLINK", "4C4E4B54", new string('1', 32), l))));    // differing md5s: it votes
    }

    [Fact]
    public void Switchboard_commit_is_the_one_games_json_says_its_discs_were_built_from()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string link = Online(card, "Link Test");
        OnlineDiscFixture.Make(link, "SBLINK", 0x4C4E4B54, "LINK TEST");
        string md5 = Md5(T1(link, "SBLINK"));
        string Commit(string sb) => JsonDocument.Parse(OnlineManifest.Build(card, Now, SwitchboardManifest.Parse(
            "{\"schema\":2,\"switchboard\":" + sb + ",\"discs\":[{\"disc\":\"SBLINK\",\"match_id\":\"4C4E4B54\",\"track01_md5\":\"" + md5 + "\"}]}"),
            "x")!).RootElement.GetProperty("switchboard_commit").GetString()!;
        Assert.Equal("224742d", Commit("""{"version":"261204","commit":"224742d"}"""));     // lab mode's gate compares the two
        foreach (var bad in new[] { "{}", """{"commit":null}""", """{"commit":"not hex"}""", "\"224742d\"" })
            Assert.Equal(SwitchboardManifest.Commit, Commit(bad));                         // none named: the pin
    }

    [Fact]
    public void Fields_are_in_order_sorted_by_disc_with_the_md5_of_the_file_on_the_card()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string bomb = Online(card, "Saturn Bomberman"), link = Online(card, "Link Test"), gh = Online(card, "Guardian Heroes");
        OnlineDiscFixture.Make(bomb, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(link, "SBLINK", 0x4C4E4B54, "LINK TEST");
        OnlineDiscFixture.Make(gh, "GH", 0xE7558C56, "GUARDIAN HEROES");
        var g = Games(("SBLINK", "4c4e4b54", Md5(T1(link, "SBLINK")), null), ("SBBOMB", "885D2558", Md5(T1(bomb, "SBBOMB")), null),
                      ("SBGH", "E7558C56", new string('f', 32), null));        // not the card's: the card's is written
        var m = Parsed(card, g);
        Assert.Equal(["format", "front", "aether_build", "switchboard_commit", "games_json_schema", "written", "discs"],
                     m.EnumerateObject().Select(p => p.Name));
        Assert.Equal(1, m.GetProperty("format").GetInt32());
        Assert.Equal("switchboard", m.GetProperty("front").GetString());
        Assert.Equal(2, m.GetProperty("games_json_schema").GetInt32());
        Assert.Equal("2026-12-04T17:23:32Z", m.GetProperty("written").GetString());
        Assert.Equal(["SBBOMB", "SBGH", "SBLINK"], m.GetProperty("discs").EnumerateArray().Select(d => d.GetProperty("disc").GetString()));
        var d1 = m.GetProperty("discs")[1];
        Assert.Equal("E7558C56", d1.GetProperty("match_id").GetString());
        Assert.False(d1.TryGetProperty("cue", out _));
        Assert.Equal("/AetherOnlineGames/Guardian Heroes/GH SWITCHBOARD (Track 01).bin", d1.GetProperty("track01").GetString());
        Assert.Equal(Md5(T1(gh, "GH")), d1.GetProperty("track01_md5").GetString());
        var raw = OnlineManifest.Build(card, Now, g, "x", "y")!;
        Assert.DoesNotContain((byte)'\n', raw);
        Assert.DoesNotContain(": ", Encoding.ASCII.GetString(raw));
        // read at write time: change the file, the manifest follows
        File.AppendAllText(T1(gh, "GH"), "\0");
        Assert.Equal(Md5(T1(gh, "GH")), Parsed(card, g).GetProperty("discs")[1].GetProperty("track01_md5").GetString());
    }

    [Fact]
    public void The_front_is_the_one_every_known_disc_agrees_on()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string a = Online(card, "A"), b = Online(card, "B");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(b, "SBLINK", 0x4C4E4B54, "LINK TEST");
        string ma = Md5(T1(a, "SBBOMB")), mb = Md5(T1(b, "SBLINK")), z = new('0', 32), o = new('1', 32);
        Assert.Equal("aether", Parsed(card, Games(("SBBOMB", "885D2558", z, ma), ("SBLINK", "4C4E4B54", o, mb))).GetProperty("front").GetString());
        Assert.Equal("switchboard", Parsed(card, Games(("SBBOMB", "885D2558", ma, null), ("SBLINK", "4C4E4B54", mb, null))).GetProperty("front").GetString());
        Assert.Equal("aether", Parsed(card, Games(("SBBOMB", "885D2558", z, null), ("SBLINK", "4C4E4B54", o, mb))).GetProperty("front").GetString());
        Assert.Contains("different fronts", Assert.Throws<OnlineManifestException>(
            () => Parsed(card, Games(("SBBOMB", "885D2558", ma, null), ("SBLINK", "4C4E4B54", o, mb)))).Message);
        Assert.Contains("no disc's Track 01", Assert.Throws<OnlineManifestException>(
            () => Parsed(card, Games(("SBBOMB", "885D2558", z, null), ("SBLINK", "4C4E4B54", o, null)))).Message);
    }

    [Fact]
    public void Over_4096_bytes_is_refused_and_an_older_file_removed()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        var entries = new List<(string, string, string, string?)>();
        for (int k = 0; k < 30; k++)
        {
            uint id = 0x10000000u + (uint)k;
            string f = Online(card, $"A Rather Long Online Game Folder Name {k:00}");
            OnlineDiscFixture.Make(f, $"D{k:00}", id, $"GAME {k}");
            entries.Add(($"SBD{k:00}", id.ToString("X8"), Md5(T1(f, $"D{k:00}")), null));
        }
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        File.WriteAllText(man, "{}");
        Assert.Contains("over the 4096", Assert.Throws<OnlineManifestException>(() => OnlineManifest.Write(card, null, Now, Games([.. entries]))).Message);
        Assert.False(File.Exists(man));
        Assert.True(OnlineManifest.Write(card, null, Now, Games([.. entries.Take(5)]))!.Length <= OnlineManifest.Max);
        Assert.True(File.Exists(man));
    }

    [Fact]
    public void A_disc_not_at_the_pin_is_left_out_and_no_discs_removes_the_file()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        File.WriteAllText(man, "{}");
        Assert.Null(OnlineManifest.Write(card, null, Now, Games()));
        Assert.False(File.Exists(man));
        string a = Online(card, "A");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Online(card, "Mine"), "MINE", 0x12345678, "MY OWN PORT");
        var notes = new List<string>();
        var m = JsonDocument.Parse(OnlineManifest.Build(card, Now, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB")), null)), "v", "c", notes)!).RootElement;
        Assert.Equal(["SBBOMB"], m.GetProperty("discs").EnumerateArray().Select(d => d.GetProperty("disc").GetString()));
        Assert.Contains(notes, n => n.Contains("12345678", StringComparison.Ordinal));
    }

    [Fact]
    public void A_non_ascii_path_is_refused()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string a = Online(card, "Bomberman é");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        Assert.Contains("ASCII", Assert.Throws<OnlineManifestException>(() => Parsed(card, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB")), null)))).Message);
    }

    [Fact]
    public void The_aether_build_comes_from_the_cards_autoboot_iso()
    {
        using var t = new TempCard();
        string iso = Path.Combine(t.Dir, "autoboot.iso");
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0junk Aether 0.3 007dafb-dirty 2026-11-30\0"));
        Assert.Equal("0.3-007dafb", OnlineManifest.BuildOfIso(iso));
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0Aether 0.3 dev\0"));
        Assert.Equal("0.3-dev", OnlineManifest.BuildOfIso(iso));
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0nothing\0"));
        Assert.Null(OnlineManifest.BuildOfIso(iso));
        Assert.StartsWith(VibeMenuCardManager.Core.About.Credits.Version + "-", OnlineManifest.AetherBuildOf(t.Dir));
    }

    [Fact]
    public void The_shipped_pin_reads_its_schema()
    {
        Assert.Contains(SwitchboardManifest.Embedded.Schema, SwitchboardManifest.Schemas);
        using var doc = JsonDocument.Parse(File.ReadAllText(Repo.P("online/switchboard/games.json")));
        Assert.Equal(doc.RootElement.GetProperty("schema").GetInt32(), SwitchboardManifest.Embedded.Schema);
    }

    // ---- ONLINE.MD5 ----

    static (string Card, string A, string B, SwitchboardManifest G) TwoDiscs(TempCard t)
    {
        string card = NewCard(t), a = Online(card, "A"), b = Online(card, "B");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(b, "SBLINK", 0x4C4E4B54, "LINK TEST");
        return (card, a, b, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB")), null), ("SBLINK", "4C4E4B54", Md5(T1(b, "SBLINK")), null)));
    }

    /// <summary>What a save does (Write's steps): the Track 01s it read whole.</summary>
    static List<string> Reads(string card, SwitchboardManifest g, bool rehash = false)
    {
        var fs = new VibeMenuCardManager.Core.Saves.CardFs(card);
        var cache = OnlineManifest.LoadCache(fs, rehash);
        OnlineManifest.Build(card, Now, g, "v", "c", cache: cache);
        OnlineManifest.SaveCache(fs, cache);
        return [.. cache.Reads.Select(r => Path.GetFileName(r))];
    }

    static readonly DateTime Old = new(2020, 1, 1, 0, 0, 0, DateTimeKind.Utc);

    [Fact]
    public void A_cache_hit_reads_nothing_and_nothing_is_written_when_nothing_changed()
    {
        using var t = new TempCard();
        var (card, a, _, g) = TwoDiscs(t);
        string man = Path.Combine(card, "aether", OnlineManifest.Name), md5s = Path.Combine(card, "aether", OnlineManifest.CacheName);
        Assert.Equal(["SBBOMB SWITCHBOARD (Track 01).bin", "SBLINK SWITCHBOARD (Track 01).bin"], Reads(card, g).Order());
        Assert.StartsWith("ONLINE.MD5 1\n", File.ReadAllText(md5s));
        Assert.Empty(Reads(card, g));
        var first = OnlineManifest.Write(card, null, Now, g)!;
        File.SetLastWriteTimeUtc(man, Old);
        File.SetLastWriteTimeUtc(md5s, Old);
        Assert.NotNull(OnlineManifest.Write(card, null, Now.AddDays(1), g));
        Assert.Equal(Old, File.GetLastWriteTimeUtc(man));                 // the same discs: neither file written
        Assert.Equal(Old, File.GetLastWriteTimeUtc(md5s));
        Assert.Equal(first, File.ReadAllBytes(man));
        OnlineManifest.Write(card, null, Now.AddDays(1), g, force: true);  // online-man's: always written
        Assert.NotEqual(first, File.ReadAllBytes(man));
        Assert.True(OnlineManifest.Same(first, File.ReadAllBytes(man)));
    }

    [Fact]
    public void A_changed_size_or_mtime_is_read_again_and_rehash_reads_every_one()
    {
        using var t = new TempCard();
        var (card, a, _, g) = TwoDiscs(t);
        Reads(card, g);
        string p = T1(a, "SBBOMB");
        File.SetLastWriteTimeUtc(p, File.GetLastWriteTimeUtc(p).AddSeconds(2));
        Assert.Equal(["SBBOMB SWITCHBOARD (Track 01).bin"], Reads(card, g));
        var time = File.GetLastWriteTimeUtc(p);
        using (var f = new FileStream(p, FileMode.Append)) f.Write(new byte[2352]);
        File.SetLastWriteTimeUtc(p, time);                                  // a new size, the old time
        Assert.Equal(["SBBOMB SWITCHBOARD (Track 01).bin"], Reads(card, g));
        Assert.Equal(Md5(p), Parsed(card, g).GetProperty("discs")[0].GetProperty("track01_md5").GetString());
        Assert.Empty(Reads(card, g));
        Assert.Equal(2, Reads(card, g, rehash: true).Count);
    }

    [Fact]
    public void A_removed_disc_drops_out_and_a_refusal_keeps_the_md5s_read()
    {
        using var t = new TempCard();
        var (card, a, b, g) = TwoDiscs(t);
        string md5s = Path.Combine(card, "aether", OnlineManifest.CacheName);
        var bad = Games(("SBBOMB", "885D2558", new string('0', 32), null), ("SBLINK", "4C4E4B54", new string('1', 32), null));
        Assert.Throws<OnlineManifestException>(() => OnlineManifest.Write(card, null, Now, bad));
        Assert.Contains("SBLINK", File.ReadAllText(md5s));
        Assert.Empty(Reads(card, g));
        Directory.Delete(b, recursive: true);
        Assert.Empty(Reads(card, g));
        Assert.DoesNotContain("SBLINK", File.ReadAllText(md5s));
        Directory.Delete(a, recursive: true);
        Assert.Null(OnlineManifest.Write(card, null, Now, g));
        Assert.False(File.Exists(md5s));
    }

    // 2026-12-10 (the AETHER card, div-4 set): a writer at another pin refused the card's unchanged discs and deleted its
    // ONLINE.MAN, so lab mode's S0 gate said "no card manifest". A refusal keeps an older ONLINE.MAN that still lists
    // exactly the card's switchboard discs (by Track 01 path and md5); onlineman.py's describes, the same rule.
    static (string Card, string Wh, string Bomb, SwitchboardManifest BuiltAt, SwitchboardManifest Other) TwoPins(TempCard t)
    {
        string card = NewCard(t);
        string wh = Online(card, "SBWH4P"), bomb = Online(card, "SBBOMBP");
        OnlineDiscFixture.Make(wh, "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P");
        OnlineDiscFixture.Make(bomb, "SBBOMBP", 0x20EB4DDD, "SATURN BOMBERMAN");
        var builtAt = Games(("SBWH4", "32EDF8AD", Md5(T1(wh, "SBWH4P")), new string('a', 32)), ("SBBOMB", "20EB4DDD", Md5(T1(bomb, "SBBOMBP")), new string('b', 32)));
        var other = Games(("SBWH4", "32EDF8AD", new string('c', 32), new string('d', 32)), ("SBBOMB", "20EB4DDD", new string('e', 32), new string('f', 32)));
        return (card, wh, bomb, builtAt, other);
    }

    [Fact]
    public void A_writer_at_another_pin_keeps_a_manifest_that_still_describes_the_card()
    {
        using var t = new TempCard();
        var (card, _, _, builtAt, other) = TwoPins(t);
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        var old = OnlineManifest.Write(card, null, Now, builtAt)!;
        Assert.Contains("no disc's Track 01", Assert.Throws<OnlineManifestException>(() => OnlineManifest.Write(card, null, Now, other)).Message);
        Assert.True(File.Exists(man), "a refusal at another pin deleted an ONLINE.MAN that still matches every disc on the card");
        Assert.Equal(old, File.ReadAllBytes(man));
    }

    [Fact]
    public void A_refusal_after_a_disc_changed_was_added_or_removed_still_removes_the_manifest()
    {
        foreach (var change in new[] { "changed", "added", "removed" })
        {
            using var t = new TempCard();
            var (card, wh, bomb, builtAt, other) = TwoPins(t);
            string man = Path.Combine(card, "aether", OnlineManifest.Name);
            OnlineManifest.Write(card, null, Now, builtAt);
            if (change == "changed") OnlineDiscFixture.Make(wh, "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P REBUILT");
            else if (change == "added") OnlineDiscFixture.Make(Online(card, "SBLINK"), "SBLINK", 0x4C4E4B54, "LINK TEST");
            else Directory.Delete(bomb, recursive: true);
            Assert.Throws<OnlineManifestException>(() => OnlineManifest.Write(card, null, Now, other));
            Assert.False(File.Exists(man), change);
        }
    }

    [Fact]
    public void A_hidden_folders_disc_is_not_in_the_manifest_nor_kept_by_it()
    {
        using var t = new TempCard();
        var (card, _, _, builtAt, other) = TwoPins(t);
        OnlineDiscFixture.Make(Online(card, ".SBWH4P.bak-20261203"), "SBWH4P", 0x32EDF8AD, "WINTER HEAT 4P OLD");
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        var old = OnlineManifest.Write(card, null, Now, builtAt)!;
        Assert.Equal(2, JsonDocument.Parse(old).RootElement.GetProperty("discs").GetArrayLength());
        Assert.Throws<OnlineManifestException>(() => OnlineManifest.Write(card, null, Now, other));
        Assert.Equal(old, File.ReadAllBytes(man));         // the hidden disc does not make the card look changed
    }

    [Fact]
    public void A_cache_that_does_not_parse_counts_as_empty()
    {
        Assert.Empty(OnlineManifest.Md5Cache.Parse(null));
        Assert.Empty(OnlineManifest.Md5Cache.Parse([0xFF, 0xFE]));
        var got = OnlineManifest.Md5Cache.Parse(Encoding.ASCII.GetBytes("ONLINE.MD5 1\n" + new string('a', 32) + " 01 5 /x\n" + new string('b', 32) + " 1 5 /y\n"));
        Assert.Equal(["/y"], got.Keys);
        Assert.Equal((1L, 5L, new string('b', 32)), got["/y"]);
    }
}
