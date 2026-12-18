// VibeMenu Card Manager, GPL-3.0-or-later.
// CHEATS.PAK (contract/SPEC.md §5.15) against tools/omsat/cheatpak.py: the fixture and the shipped file read and
// rewrite byte for byte, identical records are stored once in key order, the card-update merge keeps the user's
// choices (tools/tests/test_cheatpak.py's cases), a card-only record survives a merge as it is, and a record emptied of
// cheats loses its row (the editor's rule).
using VibeMenuCardManager.Core;
using VibeMenuCardManager.Core.Formats;
using FormatException = VibeMenuCardManager.Core.Formats.FormatException;

namespace VibeMenuCardManager.Tests.Formats;

public class CheatPakTests
{
    static CheatRecord Rec(params Cheat[] cheats) => new(0x06000914, 0xC305, CheatPak.GMaster | CheatPak.GCwx, 0x06002800, 39, [.. cheats]);
    static Cheat Kai(string name, bool on = false) => new(name, on ? CheatPak.COn : (byte)0, [(0x06010000, 1, 1)]);
    static Cheat User(string name) => new(name, CheatPak.COn | CheatPak.CUser, [(0x06030000, 7, 3)]);
    static IEnumerable<(string, bool)> Shape(CheatRecord r) => r.Cheats.Select(c => (c.Name, (c.Flags & CheatPak.COn) != 0));

    [Fact]
    public void The_fixture_reads_back_and_rewrites_byte_for_byte()
    {
        var data = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.pak"));
        var recs = CheatPak.Read(data);
        Assert.Equal(["GS-9001", "T-8113H", "T-8113H-50"], recs.Keys.Order(StringComparer.Ordinal));
        Assert.Equal([("PLAYER 1", CheatPak.CHeader), ("UNLIMITED LIVES", 0), ("MAX MONEY", CheatPak.COn), ("MY CODE", CheatPak.COn | CheatPak.CUser)],
                     recs["GS-9001"].Cheats.Select(c => (c.Name, (int)c.Flags)));
        Assert.Equal(2, recs["GS-9001"].OnCount);
        Assert.Equal(data, CheatPak.Write(recs, CommonHeader.Unpack(data).BuildDate));
    }

    /// <summary>0.2, the JHL location sweep: every place tools/data/cheats/jhl_places.json records (a Kai spot held under
    /// JHL, or a measured one) is in the shipped file -- the location, GLocJhl, room for the 30 codes -- and nothing else
    /// carries GLocJhl; a card from before the sweep takes the shipped place on its update (Merge), as cheatpak.py's
    /// merge does.</summary>
    [Fact]
    public void The_sweeps_JHL_places_ship_and_a_card_update_carries_them()
    {
        var data = File.ReadAllBytes(Repo.P("tools/data/cheats/CHEATS.PAK"));
        var recs = CheatPak.Read(data);
        using var doc = System.Text.Json.JsonDocument.Parse(File.ReadAllText(Repo.P("tools/data/cheats/jhl_places.json")));
        var want = new SortedDictionary<string, uint>(StringComparer.Ordinal);
        foreach (var g in doc.RootElement.GetProperty("games").EnumerateObject())
            if (g.Value.GetProperty("result").GetString() is "kai-spot" or "measured")
                want[g.Name] = Convert.ToUInt32(g.Value.GetProperty("location").GetString(), 16);
        Assert.NotEmpty(want);
        Assert.Equal(want.Keys, recs.Where(kv => (kv.Value.Flags & CheatPak.GLocJhl) != 0).Select(kv => kv.Key)
            .OrderBy(k => k, StringComparer.Ordinal));
        foreach (var (k, loc) in want)
        {
            Assert.Equal(loc, recs[k].Location);
            Assert.Equal(CheatEditor.MaxActive, CheatEditor.Cap(recs[k]));
        }
        var old = recs.ToDictionary(kv => kv.Key, kv => kv.Value with
        {
            Location = want.ContainsKey(kv.Key) ? 0 : kv.Value.Location, Flags = (byte)(kv.Value.Flags & ~CheatPak.GLocJhl)
        });
        var merged = CheatPak.Read(CheatPak.Merge(CheatPak.Write(old), data).Data);
        foreach (var (k, loc) in want)
        {
            Assert.Equal(loc, merged[k].Location);
            Assert.NotEqual(0, merged[k].Flags & CheatPak.GLocJhl);
        }
    }

    /// <summary>The shipped file (tools/data/cheats/CHEATS.PAK, built by omsat.kaicheats): every key reads, and the C#
    /// writer gives back the same bytes -- write_pak's layout, sharing and date.</summary>
    [Fact]
    public void The_shipped_file_reads_and_rewrites_byte_for_byte()
    {
        var data = File.ReadAllBytes(Repo.P("tools/data/cheats/CHEATS.PAK"));
        var recs = CheatPak.Read(data);
        Assert.Equal(CheatPak.ReadIndex(data).Count, recs.Count);
        Assert.InRange(recs.Count, 480, 700);           // 111 at e009d69; 600 with 0.2's Kai 2024 data (strict) + public lists
        Assert.Equal(data, CheatPak.Write(recs));
        Assert.Equal(recs.Count, CheatPak.OnCounts(data).Count);
    }

    /// <summary>0.2, the JHL room flags (cheatpak.h OM_CP_G_JNOCH / JONE / NOCWX): no spare bit is left, so "the in-game
    /// reset never fits under JHL" (Gungriffon, 81046) is the pair JNOCH|JONE. The manager carries them as they are: the
    /// shipped file has the pair on 81046 alone, a record with it round-trips, and a card update takes the shipped flags.</summary>
    [Fact]
    public void The_JHL_no_IGR_pair_is_carried_as_it_is()
    {
        Assert.Equal(CheatPak.GJNoIgr, (byte)(CheatPak.GJNoCh | CheatPak.GJOne));
        var recs = CheatPak.Read(File.ReadAllBytes(Repo.P("tools/data/cheats/CHEATS.PAK")));
        Assert.Equal(["81046"], recs.Where(kv => (kv.Value.Flags & CheatPak.GJNoIgr) == CheatPak.GJNoIgr).Select(kv => kv.Key));
        var r = Rec(Kai("A", true)) with { Flags = CheatPak.GMaster | CheatPak.GCwx | CheatPak.GJNoIgr | CheatPak.GNoCwx };
        Assert.Equal(r.Flags, CheatPak.DecodeRecord(CheatPak.EncodeRecord(r)).Flags);
        var old = CheatPak.Write(new Dictionary<string, CheatRecord> { ["81046"] = Rec(Kai("A", true)) with { Flags = CheatPak.GMaster | CheatPak.GCwx | CheatPak.GJOne } });
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord> { ["81046"] = r });
        Assert.Equal(r.Flags, CheatPak.Read(CheatPak.Merge(old, nw).Data)["81046"].Flags);
    }

    [Fact]
    public void Identical_records_are_stored_once_in_key_order_and_an_empty_record_loses_its_row()
    {
        var a = Rec(Kai("A", true), Kai("B"));
        var b = Rec(Kai("C")) with { Location = 0x060FF000 };
        var data = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K2"] = a, ["K1"] = a, ["K3"] = b, ["K0"] = Rec() });
        var idx = CheatPak.ReadIndex(data);
        Assert.Equal(["K1", "K2", "K3"], idx.Select(i => i.Key));
        Assert.Equal(idx[0].Off, idx[1].Off);
        Assert.NotEqual(idx[0].Off, idx[2].Off);
        Assert.Equal(64 + 24 * 3, idx[0].Off);          // the first key's copy is the stored one
        Assert.True(idx.All(i => i.Off % 4 == 0 && i.Len % 4 == 0));
    }

    [Fact]
    public void Bad_files_and_records_are_refused()
    {
        var data = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("A")), ["K2"] = Rec(Kai("B")) });
        var bad = (byte[])data.Clone(); bad[^6] ^= 1;
        Assert.Contains("record CRC", Assert.Throws<FormatException>(() => CheatPak.Read(bad)).Message);
        bad = (byte[])data.Clone(); bad[64 + 3] ^= 1;
        Assert.Contains("table CRC", Assert.Throws<FormatException>(() => CheatPak.Read(bad)).Message);
        Assert.ThrowsAny<Exception>(() => CheatPak.Read(data[..100]));
        Assert.Throws<FormatException>(() => CheatPak.EncodeRecord(Rec(new Cheat("H", CheatPak.CHeader | CheatPak.COn, []))));
        Assert.Throws<FormatException>(() => CheatPak.EncodeRecord(Rec(new Cheat(new string('x', 31), 0, [(0, 0, 0)]))));
        Assert.Throws<FormatException>(() => CheatPak.EncodeRecord(Rec([.. Enumerable.Range(0, 256).Select(i => Kai($"C{i}"))])));
        Assert.Empty(CheatPak.OnCounts(bad));
        Assert.Empty(CheatPak.OnCounts(null));
    }

    [Fact]
    public void A_merge_keeps_the_users_choices_and_card_only_games()
    {
        var cardOnly = new CheatRecord(0x06000914, 0xC305, 0, 0, 8, [User("Kept")]);   // the editor's default master
        var old = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(Kai("Lives", true), Kai("Lives"), Kai("Gone", true), User("Mine")),
            ["OLDONLY"] = cardOnly,
        });
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(new Cheat("Group", CheatPak.CHeader, []), Kai("Lives"), Kai("Lives", true), Kai("Fresh", true)),
            ["NEWONLY"] = Rec(Kai("X")),
        });
        var (outb, rep) = CheatPak.Merge(old, nw);
        var r = CheatPak.Read(outb);
        Assert.Equal([("Group", false), ("Lives", true), ("Lives", false), ("Fresh", true), ("Mine", true)], Shape(r["K1"]));
        Assert.True((r["K1"].Cheats[^1].Flags & CheatPak.CUser) != 0);
        Assert.Equal(CheatPak.EncodeRecord(cardOnly), CheatPak.EncodeRecord(r["OLDONLY"]));   // master fields and all
        Assert.Contains("NEWONLY", r.Keys);
        Assert.Equal((1, 1, null), (rep.Merged, rep.KeptCardOnly, rep.OldError));
        Assert.Equal(outb, CheatPak.Merge(outb, nw).Data);                                   // merging again changes nothing
        Assert.Equal(outb, CheatPak.Merge(outb, outb).Data);                                 // user cheats never doubled
    }

    /// <summary>test_cheatpak.py test_merge_matches_names_without_case: 0.1's upper-case names, 0.2's mixed ones.</summary>
    [Fact]
    public void A_merge_matches_cheat_names_without_case()
    {
        var old = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(Kai("INFINITE MONEY", true), Kai("MAX LIVES"), Kai("MAX LIVES", true)),
        });
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(Kai("Infinite Money"), Kai("Max Lives", true), Kai("Max lives")),
        });
        var r = CheatPak.Read(CheatPak.Merge(old, nw).Data);
        Assert.Equal([("Infinite Money", true), ("Max Lives", false), ("Max lives", true)], Shape(r["K1"]));
    }

    /// <summary>test_cheatpak.py test_merge_matches_a_renamed_cheat_by_its_codes.</summary>
    [Fact]
    public void A_merge_matches_a_renamed_cheat_by_its_code_lines()
    {
        var old = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(new Cheat("INFINITE ENERGY", CheatPak.COn, [(0x06050000, 0x80, 1)]), Kai("Other", true)),
        });
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(new Cheat("Unl Energy", 0, [(0x06050000, 0x80, 1)]), new Cheat("Unl Lives", 0, [(0x06050010, 3, 1)])),
        });
        var r = CheatPak.Read(CheatPak.Merge(old, nw).Data);
        Assert.Equal([("Unl Energy", true), ("Unl Lives", false)], Shape(r["K1"]));
    }

    [Fact]
    public void A_merge_with_no_or_a_corrupt_card_copy_gives_the_shipped_file()
    {
        var nw = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.pak"));
        Assert.Equal(nw, CheatPak.Merge(null, nw).Data);
        var (outb, rep) = CheatPak.Merge("OMSATCHT garbage"u8.ToArray(), nw);
        Assert.Equal(nw, outb);
        Assert.NotNull(rep.OldError);
    }

    /// <summary>A card file whose record badKey fails its record CRC (one byte flipped inside it), the table still good.</summary>
    internal static byte[] OneBad(CheatRecord good, string badKey = "K2")
    {
        var d = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = good, [badKey] = Rec(Kai("Other"), Kai("Different", true)) });
        var (_, off, _) = CheatPak.ReadIndex(d).Single(r => r.Key == badKey);
        d[off + 8] ^= 0xFF;
        return d;
    }

    internal static CheatRecord CardK1() => Rec(Kai("Lives"), Kai("Ammo", true), User("Mine"));   // a user tick and a user cheat
    internal static byte[] Shipped() => CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("Lives", true), Kai("Ammo")), ["K2"] = Rec(Kai("Shipped")) });

    /// <summary>cheatpak.py test_one_unreadable_record_is_set_aside_and_the_rest_merged: one record that does not read
    /// no longer sends the whole card copy aside -- every other record's choices and user cheats are merged.</summary>
    [Fact]
    public void One_unreadable_record_is_set_aside_and_the_rest_merged()
    {
        var old = OneBad(CardK1());
        Assert.Throws<FormatException>(() => CheatPak.Read(old));
        var (outb, rep) = CheatPak.Merge(old, Shipped());
        Assert.Null(rep.OldError);
        Assert.Equal(["K2"], rep.Unreadable);
        Assert.Equal(1, rep.Merged);
        var r = CheatPak.Read(outb);
        Assert.Equal([("Lives", false), ("Ammo", true), ("Mine", true)], Shape(r["K1"]));
        Assert.True((r["K1"].Cheats[^1].Flags & CheatPak.CUser) != 0);
        Assert.Equal(CheatPak.EncodeRecord(CheatPak.Read(Shipped())["K2"]), CheatPak.EncodeRecord(r["K2"]));
        var (out2, rep2) = CheatPak.Merge(OneBad(CardK1(), "ONLYCARD"), Shipped());
        Assert.Equal(["ONLYCARD"], rep2.Unreadable);
        Assert.False(CheatPak.Read(out2).ContainsKey("ONLYCARD"));
        Assert.Empty(CheatPak.Merge(CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = CardK1() }), Shipped()).Report.Unreadable);
    }

    [Fact]
    public void A_good_appended_record_or_a_removal_supersedes_an_unreadable_base_one()
    {
        var (outb, rep) = CheatPak.Merge(Append(OneBad(CardK1()), "K2", Rec(Kai("Shipped", true))), Shipped());
        Assert.Empty(rep.Unreadable);
        Assert.True(CheatPak.Read(outb)["K2"].Cheats[0].On);
        Assert.Empty(CheatPak.Merge(Append(OneBad(CardK1()), "K2", null), Shipped()).Report.Unreadable);
    }

    [Fact]
    public void A_set_aside_never_takes_an_earlier_baks_name()
    {
        using var d = new TempCard();
        Assert.Equal("CHEATS.BAK", CheatPak.BakNameFor(d.Dir));
        File.WriteAllBytes(Path.Combine(d.Dir, "CHEATS.BAK"), [1]);
        Assert.Equal("CHEATS2.BAK", CheatPak.BakNameFor(d.Dir));
        File.WriteAllBytes(Path.Combine(d.Dir, "CHEATS2.BAK"), [2]);
        Assert.Equal("CHEATS3.BAK", CheatPak.BakNameFor(d.Dir));
    }

    [Fact]
    public void A_merge_that_does_not_fit_keeps_the_card_record()
    {
        var old = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec([.. Enumerable.Range(0, 200).Select(i => User($"U{i}"))]) });
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec([.. Enumerable.Range(0, 60).Select(i => Kai($"C{i}"))]) });
        var (outb, rep) = CheatPak.Merge(old, nw);
        Assert.Equal(["K1"], rep.KeptUnfitted);
        Assert.Equal(CheatPak.EncodeRecord(CheatPak.Read(old)["K1"]), CheatPak.EncodeRecord(CheatPak.Read(outb)["K1"]));
    }

    [Fact]
    public void The_card_copy_is_CHEATS_PAK_else_its_NEW()
    {
        using var t = new TempCard();
        string vm = Path.Combine(t.Dir, "aether");
        Directory.CreateDirectory(vm);
        Assert.Null(CheatPak.ReadCardCopy(vm));
        File.WriteAllBytes(Path.Combine(vm, CheatPak.NewName), [2]);
        Assert.Equal([2], CheatPak.ReadCardCopy(vm));
        File.WriteAllBytes(Path.Combine(vm, CheatPak.Name), [1]);
        Assert.Equal([1], CheatPak.ReadCardCopy(vm));
    }

    // --- version 2: the console's appended tail (test_cheatpak.py's cases) ---------------------------------------

    static byte[] Append(byte[] d, string key, CheatRecord? r) => [.. d, .. CheatPak.TailEntry(key, r)];

    [Fact]
    public void The_v1_and_tail_fixtures_read()
    {
        var v1 = CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.v1.pak")));
        var v2 = CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.pak")));
        Assert.Equal(CheatPak.Write(v2), CheatPak.Write(v1));
        var t = CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.tail.pak")));
        Assert.Equal(["GS-9001", "T-1234G", "T-8113H-50"], t.Keys.Order(StringComparer.Ordinal));
        Assert.Equal([("PLAYER 1", false), ("UNLIMITED LIVES", true), ("MAX MONEY", true), ("MY CODE", true), ("MY SECOND", true)],
                     Shape(t["GS-9001"]));
        Assert.Equal(3, CheatPak.ReadTail(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.tail.pak"))).Count);
    }

    [Fact]
    public void Tail_appends_win_and_a_torn_one_is_ignored()
    {
        var b = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("A")), ["K2"] = Rec(Kai("B")) });
        Assert.Empty(CheatPak.ReadTail(b));
        var d = Append(b, "K1", Rec(Kai("A", true), User("Mine")));
        d = Append(d, "K3", Rec(User("New game")));
        d = Append(d, "K2", null);
        var r = CheatPak.Read(d);
        Assert.Equal(["K1", "K3"], r.Keys.Order());
        Assert.Equal([("A", true), ("Mine", true)], Shape(r["K1"]));
        var torn = Append(d, "K1", Rec(Kai("Z")))[..^5];
        Assert.Equal(CheatPak.EncodeRecord(r["K1"]), CheatPak.EncodeRecord(CheatPak.Read(torn)["K1"]));
        var bad = Append(d, "K1", Rec(Kai("Z")));
        bad[^6] ^= 1;
        Assert.Equal(["K1", "K3"], CheatPak.Read(Append(bad, "K3", null)).Keys.Order());
    }

    [Fact]
    public void The_python_writer_and_this_one_agree_on_a_tail()
    {
        var b = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("A")) });
        var e = CheatPak.TailEntry("K1", Rec(Kai("A", true)));
        Assert.Equal("OMCT"u8.ToArray(), e[..4]);
        Assert.Equal(CheatPak.TailHdr + CheatPak.EncodeRecord(Rec(Kai("A", true))).Length, e.Length);
        Assert.Equal(3, Be.Get16(b, 8));                                    // version 3
    }

    [Fact]
    public void A_01_file_reads_fifty_user_cheats_fit_and_compaction_is_lossless()
    {
        var v1 = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("A")) });
        Be.Put16(v1, 8, 1);                                                 // a 0.1 card's file
        Assert.Equal("A", CheatPak.Read(v1)["K1"].Cheats[0].Name);
        var d = CheatPak.Write(CheatPak.Read(v1));
        for (int i = 0; i < 50; i++)
        {
            var r = CheatPak.Read(d)["K1"];
            d = Append(d, "K1", r with { Cheats = [.. r.Cheats, new Cheat($"Mine {i}", CheatPak.COn | CheatPak.CUser, [((uint)(0x06070000 + 2 * i), (ushort)i, 1)])] });
        }
        var before = CheatPak.Read(d);
        Assert.Equal(51, before["K1"].Cheats.Count);
        var after = CheatPak.Write(before);
        Assert.Empty(CheatPak.ReadTail(after));
        Assert.Equal(CheatPak.EncodeRecord(before["K1"]), CheatPak.EncodeRecord(CheatPak.Read(after)["K1"]));
    }

    [Fact]
    public void A_file_past_the_old_cap_writes_and_reads()
    {
        var recs = Enumerable.Range(0, 60).ToDictionary(i => $"K{i:D5}",
            i => Rec(new Cheat($"N{i}", 0, [.. Enumerable.Repeat(((uint)(0x06070000 + 2 * i), (ushort)0, (byte)1), 255)])));
        var big = CheatPak.Write(recs);
        Assert.True(big.Length > 0x1C000);
        Assert.Equal(60, CheatPak.Read(big).Count);
    }

    [Fact]
    public void An_update_keeps_the_users_appended_cheats()
    {
        var card = Append(CheatPak.Write(new Dictionary<string, CheatRecord> { ["K1"] = Rec(Kai("A")) }), "K1", Rec(Kai("A", true), User("Mine")));
        var nw = CheatPak.Write(new Dictionary<string, CheatRecord>
        {
            ["K1"] = Rec(Kai("A"), new Cheat("New", 0, [(0x06020000, 5, 1)])),
            ["K2"] = Rec(Kai("B")),
        });
        var (outb, _) = CheatPak.Merge(card, nw);
        Assert.Equal([("A", true), ("New", false), ("Mine", true)], Shape(CheatPak.Read(outb)["K1"]));
        Assert.Empty(CheatPak.ReadTail(outb));
    }
    // version 3 (variant cheats, several ticked): make_fixtures.py's tiny.cheats.var.pak -- read, rewritten byte for
    // byte, ticks made and kept, labels (300 of them: u16 indices); version 2 still reads; a card update carries the
    // ticks by codes; a 0.2 card's on cheats all become ticks (no narrowing); the cap refuses the 31st code
    [Fact]
    public void Variant_cheats_read_tick_and_rewrite_byte_for_byte()
    {
        var data = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.var.pak"));
        var recs = CheatPak.Read(data);
        Assert.Equal(data, CheatPak.Write(recs, CommonHeader.Unpack(data).BuildDate));
        var r = recs["GS-9010"];
        var p1 = r.Cheats[1];
        Assert.Equal("PLAYER 1 IS", p1.Name);
        Assert.Equal([false, true, false], p1.Variants!.Select(v => v.On));
        Assert.Equal(["RYU", "KEN", "SAGAT"], p1.Variants!.Select(v => v.Label));
        Assert.Equal("KEN", CheatEditor.TickedText(p1));
        Assert.Equal("2 on", CheatEditor.TickedText(r.Cheats[3]));
        Assert.Equal("1/4", CheatEditor.VariantText(r.Cheats[3], 0));
        Assert.Equal(6, CheatEditor.Active(r));
        var r2 = CheatEditor.TickVariant(r, 1, 2, true);
        Assert.Equal([(0x0604F626u, (ushort)0x0100, (byte)1), (0x0604F626u, (ushort)0x0B00, (byte)1)], CheatPak.ArmedCodes(r2.Cheats[1]));
        r2 = CheatEditor.TickVariant(CheatEditor.TickVariant(r2, 1, 1, false), 1, 2, false);
        Assert.False(r2.Cheats[1].On);
        var back = CheatPak.DecodeRecord(CheatPak.EncodeRecord(CheatEditor.TickVariant(r, 4, 1, true)));
        Assert.True(back.Cheats[4].Variants![1].On);
        Assert.True(back.Cheats[4].On);
        Assert.Throws<CheatEditException>(() => CheatEditor.TickVariant(r, 2, 0, true));     // an ordinary cheat
        Assert.Throws<CheatEditException>(() => CheatEditor.TickVariant(r, 1, 3, true));
        var wide = recs["T-0300G"];
        Assert.Equal("A149", wide.Cheats[0].Variants![149].Label);
        Assert.True(wide.Cheats[0].Variants![149].On);
        var w2 = wide with { Flags = (byte)(wide.Flags | CheatPak.GMaster) };
        for (int v = 1; v < 29; v++) w2 = CheatEditor.TickVariant(w2, 0, v, true);      // with the fixture's 2: 30
        var full = Assert.Throws<CheatEditException>(() => CheatEditor.TickVariant(w2, 0, 29, true));
        Assert.Contains("slots left", full.Message);
        Assert.Equal(4, CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.v2.pak")))["GS-9001"].Cheats.Count);
        // the card had KEN and SAGAT; the next list has the variants in another order: the same two ticked
        var card = CheatPak.Write(new Dictionary<string, CheatRecord> { ["GS-9010"] = CheatEditor.TickVariant(r, 1, 2, true) });
        var p1n = p1 with { Variants = [p1.Variants![2] with { On = false }, p1.Variants[0], p1.Variants[1] with { On = false }], Flags = 0,
                            Codes = [(0x0604F626, 0x0B00, 1)] };
        var shipped = CheatPak.Write(new Dictionary<string, CheatRecord> { ["GS-9010"] = r with { Cheats = [r.Cheats[0], p1n, .. r.Cheats.Skip(2).Take(3)] } });
        var (mo, rep) = CheatPak.Merge(card, shipped);
        var merged = CheatPak.Read(mo)["GS-9010"];
        Assert.Equal([true, false, true], merged.Cheats[1].Variants!.Select(v => v.On));
        Assert.Equal(0, rep.Narrowed);
        Assert.Equal("MY CODE", merged.Cheats[^1].Name);
    }

    /// <summary>A 0.2 card before variants (separate cheats, two on) updated to a list with them: both ticked.</summary>
    [Fact]
    public void An_update_to_variants_ticks_every_cheat_that_was_on()
    {
        var old = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec(
            new Cheat("Player 1 is Ryu", 0, [(0x0604F626, 0, 1)]), new Cheat("Player 1 is Ken", CheatPak.COn, [(0x0604F626, 0x100, 1)]),
            new Cheat("Player 1 is Sagat", CheatPak.COn, [(0x0604F626, 0xB00, 1)]), User("Mine")) });
        var v = new Cheat("Player 1", 0, [(0x0604F626, 0, 1)])
        {
            Variants = [new("Ryu", [(0x0604F626u, (ushort)0)]), new("Ken", [(0x0604F626u, (ushort)0x100)]), new("Sagat", [(0x0604F626u, (ushort)0xB00)])],
        };
        var (outb, rep) = CheatPak.Merge(old, CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec(v) }));
        var r = CheatPak.Read(outb)["K"];
        Assert.Equal([("Player 1", true), ("Mine", true)], Shape(r));
        Assert.Equal([false, true, true], r.Cheats[0].Variants!.Select(x => x.On));
        Assert.Equal(0, rep.Narrowed);
    }

    /// <summary>Review 2026-11-28: a repeated label never moves a tick; a merge too big in bytes keeps the card's record;
    /// a family's on cheats all stay on (cheatpak.py's same cases).</summary>
    [Fact]
    public void Merge_review_cases()
    {
        var v = new Cheat("Infinite Health", 0, [(0x06010000, 1, 1)])
        {
            Variants = [new("Level 2", [(0x06010000u, (ushort)1)]), new("Level 3", [(0x06010004u, (ushort)1)]), new("Level 2", [(0x06010008u, (ushort)1)])],
        };
        v = CheatPak.Tick(v, 2, true);
        var card = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec(v) });
        Assert.Equal([false, false, true], CheatPak.Read(CheatPak.Merge(card, card).Data)["K"].Cheats[0].Variants!.Select(x => x.On));

        var old = Rec([.. Enumerable.Range(0, 200).Select(i => new Cheat($"MINE {i:D3} " + new string('X', 20), CheatPak.CUser, [((uint)(0x06070000 + 2 * i), (ushort)i, (byte)1)]))]);
        var big = new Cheat("Fam", 0, [(0x06010000, 0, 1), (0x06020000, 0, 1)])
        {
            Variants = [.. Enumerable.Range(0, 255).Select(i => new CheatVariant($"L{i:D28}", [((uint)(0x06010000 + 4 * i), (ushort)i), ((uint)(0x06020000 + 4 * i), (ushort)i)]))],
        };
        var (m, fitted) = CheatPak.MergeRecord(old, Rec(big));
        Assert.False(fitted);
        Assert.Same(old, m);

        var o3 = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec([.. Enumerable.Range(0, 3).Select(i => new Cheat($"Turret {i}", CheatPak.COn, [((uint)(0x06010000 + 4 * i), (ushort)1, (byte)1)]))]) });
        var fam = new Cheat("Turret", 0, [(0x06010000, 1, 1)]) { Variants = [.. Enumerable.Range(0, 3).Select(i => new CheatVariant(null, [((uint)(0x06010000 + 4 * i), (ushort)1)]))] };
        var (outb, rep) = CheatPak.Merge(o3, CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec(fam) }));
        Assert.Equal(0, rep.Narrowed);
        Assert.Equal(3, CheatPak.ArmedCodes(CheatPak.Read(outb)["K"].Cheats[0]).Count);
    }

    /// <summary>Review of the ticks: a list that adds to, renames or splits a family ticks only what the user had on
    /// (cheatpak.py test_a_regrouped_list_ticks_only_what_the_user_had_on).</summary>
    [Fact]
    public void A_regrouped_list_ticks_only_what_the_user_had_on()
    {
        static Cheat Fam(string name, int n) => new(name, 0, [(0x06010000, 1, 1)])
        {
            Variants = [.. Enumerable.Range(0, n).Select(k => new CheatVariant($"L{k}", [((uint)(0x06010000 + 4 * k), (ushort)1)]))],
        };
        var card = CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = Rec(CheatPak.Tick(Fam("Unl HP", 4), 3, true)) });
        var news = new[]
        {
            Rec(Fam("Unl HP", 5)), Rec(Fam("Infinite HP", 4)),
            Rec([.. Enumerable.Range(0, 4).Select(k => new Cheat($"HP {k}", 0, [((uint)(0x06010000 + 4 * k), (ushort)1, (byte)1)]))]),
        };
        foreach (var nw in news)
        {
            var (outb, rep) = CheatPak.Merge(card, CheatPak.Write(new Dictionary<string, CheatRecord> { ["K"] = nw }));
            Assert.Equal([(0x0601000Cu, (ushort)1, (byte)1)], CheatPak.Read(outb)["K"].Cheats.SelectMany(CheatPak.ArmedCodes));
            Assert.Equal(0, rep.Narrowed);
        }
    }

    /// <summary>Amounts (the checklist's "x 50"): T-0050G read, written byte for byte, the launch values, an 8-bit
    /// code's amounts within its width, set and kept, and an update carrying each tick's amount by its codes.</summary>
    [Fact]
    public void Amounts_round_trip_clamp_and_carry()
    {
        var data = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.var.pak"));
        var recs = CheatPak.Read(data);
        Assert.Equal(data, CheatPak.Write(recs, CommonHeader.Unpack(data).BuildDate));
        var r = recs["T-0050G"];
        var items = r.Cheats[0];
        Assert.True(items.HasAmounts);
        Assert.Equal([(0x0604A671u, (ushort)0x32, (byte)3), (0x0604A674u, (ushort)99, (byte)3)], CheatPak.ArmedCodes(items));
        Assert.Equal([(0x06050000u, (ushort)10, (byte)1)], CheatPak.ArmedCodes(r.Cheats[1]));
        Assert.Equal([1, 10, 50, 99], CheatEditor.AmountChoices(items, 1).Select(x => (int)x.Value));
        Assert.All(Enumerable.Range(0, 6).SelectMany(v => CheatEditor.AmountChoices(items, v)), x => Assert.True(x.Value <= 0xFF));
        var r2 = CheatEditor.SetAmount(r, 0, 1, 2);                    // x 10
        Assert.Equal((ushort)10, CheatPak.ArmedCodes(CheatPak.DecodeRecord(CheatPak.EncodeRecord(r2)).Cheats[0])[0].Value);
        Assert.Throws<CheatEditException>(() => CheatEditor.SetAmount(r, 0, 1, 5));
        Assert.Equal(3, CheatEditor.Active(r));                         // an amount costs no slot
        // an update with the variants reordered: the tick and its x 99 stay with the same codes
        var card = CheatPak.Write(new Dictionary<string, CheatRecord> { ["T-0050G"] = r });
        var rev = items with { Variants = [.. Enumerable.Reverse(items.Variants!).Select(v => v with { On = false, Amount = 0 })], Flags = 0,
                               Codes = [(0x0604A675, 0x32, 3)] };
        var shipped = CheatPak.Write(new Dictionary<string, CheatRecord> { ["T-0050G"] = r with { Cheats = [rev, r.Cheats[1]] } });
        var (mo, rep) = CheatPak.Merge(card, shipped);
        var m = CheatPak.Read(mo)["T-0050G"].Cheats[0];
        Assert.Equal([(0x0604A674u, (ushort)99, (byte)3), (0x0604A671u, (ushort)0x32, (byte)3)], CheatPak.ArmedCodes(m));
        Assert.Equal(0, rep.Narrowed);
        var two = new Cheat("Max EXP", 0, [(0x06010000, 0xFFFF, 1), (0x06010002, 0xFFFF, 1)])
        {
            Variants = [new(null, [(0x06010000u, (ushort)0xFFFF), (0x06010002u, (ushort)0xFFFF)]), new(null, [(0x06010010u, (ushort)0xFFFF), (0x06010012u, (ushort)0xFFFF)])],
            HasAmounts = true,
        };
        Assert.Throws<FormatException>(() => CheatPak.EncodeRecord(Rec(two)));   // a two-code variant: no amounts
    }

    /// <summary>A card built on 2026-11-28 (version 3 before the variant blocks' kind byte) and edited by that console
    /// (make_fixtures.py tiny.cheats.legacy.pak, 81022 verbatim from a user's card): it reads -- the appended tick
    /// wins -- and a card update carries the tick in the current layout instead of setting the file aside (OldError).
    /// (cheatpak.py's test_the_legacy_block_is_only_a_fallback: no shipped record reads as the legacy block.)</summary>
    [Fact]
    public void A_legacy_v3_card_reads_and_an_update_keeps_its_ticks()
    {
        var old = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.legacy.pak"));
        var shot = CheatPak.Read(old)["81022"].Cheats[0];
        Assert.Equal("Shot", shot.Name);
        Assert.Equal(["5 Way", "3 Way", "Graviton", "Homing"], shot.Variants!.Select(v => v.Label));
        Assert.Equal([false, false, true, false], shot.Variants!.Select(v => v.On));
        Assert.False(shot.HasAmounts);
        Assert.Equal([false, false, false, false], CheatPak.ReadBase(old)["81022"].Cheats[0].Variants!.Select(v => v.On));
        var nw = File.ReadAllBytes(Repo.P("tools/data/cheats/CHEATS.PAK"));
        var (outb, rep) = CheatPak.Merge(old, nw);
        Assert.Null(rep.OldError);
        Assert.Equal(1, rep.Merged);
        Assert.Equal(0, rep.Narrowed);
        var m = CheatPak.Read(outb)["81022"].Cheats[0];
        Assert.Equal([false, false, true, false], m.Variants!.Select(v => v.On));
        Assert.True(m.On);
    }
}
