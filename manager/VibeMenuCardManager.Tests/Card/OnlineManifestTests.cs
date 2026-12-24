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

    /// <summary>A schema-2 games.json: (disc, match id, track01_md5).</summary>
    internal static SwitchboardManifest Games(params (string Disc, string Id, string Md5)[] discs) =>
        SwitchboardManifest.Parse(JsonSerializer.Serialize(new
        {
            schema = 2,
            discs = discs.Select(d => new { disc = d.Disc, match_id = d.Id, track01_md5 = d.Md5 }),
        }))!;

    /// <summary>The header with "discs" the array of records.</summary>
    internal static JsonElement Doc(byte[] raw)
    {
        string text = Encoding.ASCII.GetString(raw);
        string head = text[..OnlineManifest.Head].TrimEnd();
        var recs = Enumerable.Range(0, (raw.Length - OnlineManifest.Head) / OnlineManifest.Rec)
                             .Select(i => text.Substring(OnlineManifest.Head + i * OnlineManifest.Rec, OnlineManifest.Rec).TrimEnd());
        return JsonDocument.Parse(System.Text.RegularExpressions.Regex.Replace(head, "\"discs\":[0-9]+}$", "\"discs\":[" + string.Join(",", recs) + "]}")).RootElement;
    }

    static JsonElement Parsed(string card, SwitchboardManifest g) => Doc(OnlineManifest.Build(card, Now, g, "0.3-abc1234", "6218c4e")!);

    [Fact]
    public void Switchboard_commit_is_the_one_games_json_says_its_discs_were_built_from()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string link = Online(card, "Link Test");
        OnlineDiscFixture.Make(link, "SBLINK", 0x4C4E4B54, "LINK TEST");
        string md5 = Md5(T1(link, "SBLINK"));
        string Commit(string sb) => Doc(OnlineManifest.Build(card, Now, SwitchboardManifest.Parse(
            "{\"schema\":2,\"switchboard\":" + sb + ",\"discs\":[{\"disc\":\"SBLINK\",\"match_id\":\"4C4E4B54\",\"track01_md5\":\"" + md5 + "\"}]}"),
            "x")!).GetProperty("switchboard_commit").GetString()!;
        Assert.Equal("224742d", Commit("""{"version":"261204","commit":"224742d"}"""));     // lab mode's gate compares the two
        foreach (var bad in new[] { "{}", """{"commit":null}""", """{"commit":"not hex"}""", "\"224742d\"" })
            Assert.Equal(SwitchboardManifest.Embedded.BuiltFrom, Commit(bad));            // none named: the bundled games.json's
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
        var g = Games(("SBLINK", "4c4e4b54", Md5(T1(link, "SBLINK"))), ("SBBOMB", "885D2558", Md5(T1(bomb, "SBBOMB"))),
                      ("SBGH", "E7558C56", new string('f', 32)));        // not the card's: the card's is written
        var raw = OnlineManifest.Build(card, Now, g, "0.3-abc1234", "6218c4e")!;
        var head = JsonDocument.Parse(raw.AsMemory(0, OnlineManifest.Head)).RootElement;
        Assert.Equal(["format", "aether_build", "switchboard_commit", "games_json_schema", "written", "discs"],
                     head.EnumerateObject().Select(p => p.Name));
        Assert.Equal(3, head.GetProperty("discs").GetInt32());
        var m = Doc(raw);
        Assert.Equal(2, m.GetProperty("format").GetInt32());
        Assert.Equal(2, m.GetProperty("games_json_schema").GetInt32());
        Assert.Equal("2026-12-04T17:23:32Z", m.GetProperty("written").GetString());
        Assert.Equal(["SBBOMB", "SBGH", "SBLINK"], m.GetProperty("discs").EnumerateArray().Select(d => d.GetProperty("disc").GetString()));
        var d1 = m.GetProperty("discs")[1];
        Assert.Equal("E7558C56", d1.GetProperty("match_id").GetString());
        Assert.False(d1.TryGetProperty("cue", out _));
        Assert.Equal("/AetherOnlineGames/Guardian Heroes/GH SWITCHBOARD (Track 01).bin", d1.GetProperty("track01").GetString());
        Assert.Equal(Md5(T1(gh, "GH")), d1.GetProperty("track01_md5").GetString());
        // fixed blocks: the header, then a record per disc, each compact JSON padded with spaces to its "\n"
        Assert.Equal(256 + 3 * 384, raw.Length);
        foreach (int at in new[] { 0, 256, 256 + 384, 256 + 2 * 384 })
        {
            int size = at == 0 ? 256 : 384;
            string b = Encoding.ASCII.GetString(raw, at, size);
            Assert.Equal('\n', b[^1]);
            Assert.DoesNotContain(": ", b);
            Assert.Equal(1, b.Count(c => c == '\n'));
        }
        // read at write time: change the file, the manifest follows
        File.AppendAllText(T1(gh, "GH"), "\0");
        Assert.Equal(Md5(T1(gh, "GH")), Parsed(card, g).GetProperty("discs")[1].GetProperty("track01_md5").GetString());
    }

    [Fact]
    public void A_disc_off_the_pin_goes_in_and_none_at_the_pin_is_refused()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string a = Online(card, "A"), b = Online(card, "B");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(b, "SBLINK", 0x4C4E4B54, "LINK TEST");
        string ma = Md5(T1(a, "SBBOMB")), mb = Md5(T1(b, "SBLINK")), z = new('0', 32), o = new('1', 32);
        var m = Parsed(card, Games(("SBBOMB", "885D2558", z), ("SBLINK", "4C4E4B54", mb)));
        Assert.Equal([ma, mb], m.GetProperty("discs").EnumerateArray().Select(d => d.GetProperty("track01_md5").GetString()));
        Assert.Contains("no disc's Track 01", Assert.Throws<OnlineManifestException>(
            () => Parsed(card, Games(("SBBOMB", "885D2558", z), ("SBLINK", "4C4E4B54", o)))).Message);
    }

    static (string Card, SwitchboardManifest G) CardOf(TempCard t, int n)
    {
        string card = NewCard(t);
        var entries = new List<(string, string, string)>();
        for (int k = 0; k < n; k++)
        {
            uint id = 0x10000000u + (uint)k;
            string f = Online(card, $"A Rather Long Online Game Folder Name {k:000}");
            OnlineDiscFixture.Make(f, $"D{k:000}", id, $"GAME {k}");
            entries.Add(($"SBD{k:000}", id.ToString("X8"), Md5(T1(f, $"D{k:000}"))));
        }
        return (card, Games([.. entries]));
    }

    /// <summary>A reader with one fixed buffer of a block: the header, then each record by its offset.</summary>
    static List<JsonElement> ReadLikeASaturn(string path)
    {
        var buf = new byte[Math.Max(OnlineManifest.Head, OnlineManifest.Rec)];
        using var f = File.OpenRead(path);
        f.ReadExactly(buf, 0, OnlineManifest.Head);
        int n = JsonDocument.Parse(buf.AsMemory(0, OnlineManifest.Head)).RootElement.GetProperty("discs").GetInt32();
        var o = new List<JsonElement>();
        for (int i = 0; i < n; i++)
        {
            f.Seek(OnlineManifest.Head + (long)i * OnlineManifest.Rec, SeekOrigin.Begin);
            f.ReadExactly(buf, 0, OnlineManifest.Rec);
            o.Add(JsonDocument.Parse(buf.AsMemory(0, OnlineManifest.Rec)).RootElement.Clone());
        }
        Assert.Equal(-1, f.ReadByte());
        return o;
    }

    // 25 discs made 4.8 KB of format 1, over the 4,096 the disc read: refused, and the card had no ONLINE.MAN
    [Theory]
    [InlineData(25)]
    [InlineData(30)]
    [InlineData(200)]
    public void Any_number_of_discs_is_written_and_read_a_record_at_a_time(int n)
    {
        using var t = new TempCard();
        var (card, g) = CardOf(t, n);
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        var data = OnlineManifest.Write(card, null, Now, g)!;
        Assert.Equal(data, File.ReadAllBytes(man));
        Assert.Equal(OnlineManifest.Head + n * OnlineManifest.Rec, data.Length);
        var recs = ReadLikeASaturn(man);
        Assert.Equal(Enumerable.Range(0, n).Select(k => $"SBD{k:000}"), recs.Select(r => r.GetProperty("disc").GetString()));
        Assert.Equal(g.Discs.Select(d => d.Track01Md5), recs.Select(r => r.GetProperty("track01_md5").GetString()));
        Assert.Equal(recs.Select(r => r.GetProperty("track01").GetString()), OnlineManifest.Records(data)!.Select(r => r.Track01));
    }

    [Fact]
    public void A_record_too_long_for_its_block_is_refused_and_an_older_file_removed()
    {
        using var t = new TempCard();
        var (card, g) = CardOf(t, 1);
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        File.WriteAllText(man, "{}");
        var d = g.Discs[0];
        Assert.Contains("block holds", Assert.Throws<OnlineManifestException>(
            () => OnlineManifest.Write(card, null, Now, Games(("SB" + new string('X', 300), d.MatchId.ToString("X8"), d.Track01Md5!)))).Message);
        Assert.False(File.Exists(man));
        Assert.Equal(OnlineManifest.Head + OnlineManifest.Rec,
                     OnlineManifest.Write(card, null, Now, Games(("SB" + new string('X', 150), d.MatchId.ToString("X8"), d.Track01Md5!)))!.Length);
    }

    [Fact]
    public void Records_takes_only_whole_format_2_blocks()
    {
        using var t = new TempCard();
        var (card, g) = CardOf(t, 2);
        var data = OnlineManifest.Build(card, Now, g, "x", "y")!;
        Assert.Equal(2, OnlineManifest.Records(data)!.Count);
        byte[] F1(byte[] d) { var c = (byte[])d.Clone(); c[10] = (byte)'1'; return c; }        // {"format":2 -> 1
        byte[] NoNl(byte[] d) { var c = (byte[])d.Clone(); c[^1] = (byte)' '; return c; }
        foreach (var bad in new byte[]?[] { null, [], "{}"u8.ToArray(), data[..^1], [.. data, (byte)' '],
                                    [.. data[..OnlineManifest.Head], .. data[(OnlineManifest.Head + OnlineManifest.Rec)..]], F1(data), NoNl(data) })
            Assert.Null(OnlineManifest.Records(bad));
    }

    // A rebuild's match ids are new: a games list that knows none of the card's discs builds nothing, and must not
    // remove an ONLINE.MAN that says exactly what is on the card (onlineman.py the same).
    [Fact]
    public void A_list_that_knows_no_disc_on_the_card_keeps_a_manifest_that_still_describes_it()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string man = Path.Combine(card, "aether", OnlineManifest.Name), a = Online(card, "A");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x4B0B0001, "SATURN BOMBERMAN", own: true);
        byte[] old = OnlineManifest.Write(card, null, Now, Games(("SBBOMB", "4B0B0001", Md5(T1(a, "SBBOMB")))))!;
        Assert.Null(OnlineManifest.Write(card, null, Now, Games(("SBDH", "A18DD9A0", new string('d', 32)))));      // knows no disc here
        Assert.True(File.Exists(man), "a list that knows none of the discs deleted an ONLINE.MAN that still matches every one");
        Assert.Equal(old, File.ReadAllBytes(man));
        OnlineDiscFixture.Make(a, "SBBOMB", 0x4B0B0001, "SATURN BOMBERMAN REBUILT", own: true);                    // the disc changed
        Assert.Null(OnlineManifest.Write(card, null, Now, Games(("SBDH", "A18DD9A0", new string('d', 32)))));
        Assert.False(File.Exists(man));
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
        var m = Doc(OnlineManifest.Build(card, Now, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB")))), "v", "c", notes)!);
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
        Assert.Contains("ASCII", Assert.Throws<OnlineManifestException>(() => Parsed(card, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB")))))).Message);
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
    public void The_aether_build_carries_a_numbered_beta()
    {
        using var t = new TempCard();
        string iso = Path.Combine(t.Dir, "autoboot.iso");
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0junk Aether 0.3 007dafb beta1\0"));
        Assert.Equal("0.3-beta1-007dafb", OnlineManifest.BuildOfIso(iso));
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0Aether 0.3 007dafb-dirty 2026-11-30 beta12\0"));
        Assert.Equal("0.3-beta12-007dafb", OnlineManifest.BuildOfIso(iso));
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0Aether 0.3 dev beta2\0"));
        Assert.Equal("0.3-beta2-dev", OnlineManifest.BuildOfIso(iso));
        File.WriteAllBytes(iso, Encoding.ASCII.GetBytes("\0Aether 0.3 007dafb betaX\0"));
        Assert.Equal("0.3-007dafb", OnlineManifest.BuildOfIso(iso));
    }

    [Fact]
    public void The_shipped_pin_reads_its_schema()
    {
        Assert.Contains(SwitchboardManifest.Embedded.Schema, SwitchboardManifest.Schemas);
        using var doc = JsonDocument.Parse(File.ReadAllText(Repo.P("online/games.json")));
        Assert.Equal(doc.RootElement.GetProperty("schema").GetInt32(), SwitchboardManifest.Embedded.Schema);
    }

    // ---- ONLINE.MD5 ----

    static (string Card, string A, string B, SwitchboardManifest G) TwoDiscs(TempCard t)
    {
        string card = NewCard(t), a = Online(card, "A"), b = Online(card, "B");
        OnlineDiscFixture.Make(a, "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(b, "SBLINK", 0x4C4E4B54, "LINK TEST");
        return (card, a, b, Games(("SBBOMB", "885D2558", Md5(T1(a, "SBBOMB"))), ("SBLINK", "4C4E4B54", Md5(T1(b, "SBLINK")))));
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
        var bad = Games(("SBBOMB", "885D2558", new string('0', 32)), ("SBLINK", "4C4E4B54", new string('1', 32)));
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
        var builtAt = Games(("SBWH4", "32EDF8AD", Md5(T1(wh, "SBWH4P"))), ("SBBOMB", "20EB4DDD", Md5(T1(bomb, "SBBOMBP"))));
        var other = Games(("SBWH4", "32EDF8AD", new string('c', 32)), ("SBBOMB", "20EB4DDD", new string('e', 32)));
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
        Assert.Equal(2, OnlineManifest.Records(old)!.Count);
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
