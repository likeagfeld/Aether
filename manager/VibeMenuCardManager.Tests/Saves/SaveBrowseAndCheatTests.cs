// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's save import picker (ImportScan, SaveImporter's picked set), the save browser (SaveBrowser: slots,
// generations, names by the build's matcher) and the cheat editor (CheatEditor's console rules, written through Save
// changes with undo). Every card here is a temp directory.
using VibeMenuCardManager.Core;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Saves;

public class SaveBrowseAndCheatTests
{
    /// <summary>A .BUP: the 64-byte "Vmem" header (record name at 0x10, comment 0x1C, date 0x28, data size 0x2C) and data.</summary>
    internal static byte[] Bup(string record, uint date = 24_000_000, int data = 8, byte fill = 1)
    {
        var b = new byte[BupFile.Hdr + data];
        "Vmem"u8.CopyTo(b);
        System.Text.Encoding.ASCII.GetBytes(record).CopyTo(b, 0x10);
        "COMMENT"u8.CopyTo(b.AsSpan(0x1C));
        Be.Put32(b, 0x28, date);
        Be.Put32(b, 0x2C, (uint)data);
        for (int i = BupFile.Hdr; i < b.Length; i++) b[i] = fill;
        return b;
    }

    static void Put(string root, string path, byte[] data)
    {
        string p = Path.Combine(root, path.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(p)!);
        File.WriteAllBytes(p, data);
    }

    // ---------- the import picker ----------

    [Fact]
    public void The_scan_lists_each_game_with_its_save_files_as_the_console_picker_does()
    {
        using var card = new TempCard();
        Put(card.Dir, "SAVES/BRAM/T-1[JU]/A.BUP", Bup("A"));
        Put(card.Dir, "SAVES/BRAM/T-1[JU]/01/B.BUP", Bup("B"));
        Put(card.Dir, "SAVES/BRAM/T-1[JU]/x/C.BUP", Bup("C"));            // not a slot folder: not counted
        Put(card.Dir, "SAVES/BRAM/_SET/D.BUP", Bup("D"));                 // a general-set backup: no row
        Put(card.Dir, "SAVES/LATEST/E.BUP", Bup("E"));
        Put(card.Dir, "satiator-saves/T-2/F.BUP", Bup("F"));
        Put(card.Dir, "satiator-saves/[SLOT19]/T-1/G.BUP", Bup("G"));
        Put(card.Dir, "satiator-saves/[SLOT25]/T-3/H.BUP", Bup("H"));      // Rings has 20 slots: not read
        Put(card.Dir, "satiator-saves/T-4/readme.txt", [1]);               // no save file: no row
        var rows = ImportScan.Scan(new CardFs(card.Dir));
        Assert.Equal([new ImportRow("T-1", 3), new ImportRow("_GENERAL", 1), new ImportRow("T-2", 1)], rows);
    }

    [Fact]
    public void A_game_the_picker_leaves_out_is_not_copied_and_a_run_with_no_picks_imports_every_game()
    {
        using var a = new TempCard();
        using var b = new TempCard();
        a.Realize(ImportGolden.Spec("merge"));
        b.Realize(ImportGolden.Spec("merge"));
        var rows = ImportScan.Scan(new CardFs(a.Dir));
        Assert.True(rows.Count >= 2, string.Join(",", rows));
        var one = rows.First(r => r.Key != ImportScan.General);
        var before = a.Manifest().Where(x => x.Path.StartsWith("aether/SAVES/", StringComparison.Ordinal)).ToList();
        var picked = SaveImporter.Run(new CardFs(a.Dir), picked: new HashSet<string> { one.Key });
        var all = SaveImporter.Run(new CardFs(b.Dir));
        Assert.True(picked.Kai + picked.Rings < all.Kai + all.Rings);
        Assert.True(picked.Kai + picked.Rings > 0);
        // everything new in /aether/SAVES belongs to the picked game (IMPORT.TXT aside)
        var added = a.Manifest().Where(x => x.Path.StartsWith("aether/SAVES/", StringComparison.Ordinal)).Except(before)
                     .Select(x => x.Path["aether/SAVES/".Length..]).Where(p => p != "IMPORT.TXT").ToList();
        Assert.NotEmpty(added);
        Assert.All(added, p => Assert.StartsWith(one.Key, p));
        // the rest still comes in later: the import is add-only and a run again finishes the job
        var rest = SaveImporter.Run(new CardFs(a.Dir));
        Assert.Equal(all.Kai + all.Rings, picked.Kai + picked.Rings + rest.Kai + rest.Rings);
    }

    // ---------- the save browser ----------

    [Fact]
    public void Folders_are_named_by_the_builds_matcher_and_otherwise_by_their_records_with_slots_and_generations()
    {
        using var card = new TempCard();
        var db = GamesDb.Read(GamesDb.Write([new GameRecord { Key = "81020", TitleEn = "Sega Rally Championship" }], [], new Dictionary<string, string>(), 20261127));
        Put(card.Dir, "aether/SAVES/MK-81020[U]/RALLY_01.BUP", Bup("RALLY_01"));
        Put(card.Dir, "aether/SAVES/MK-81020[U]/03/G000/G00001/RALLY_01.BUP", Bup("RALLY_01", fill: 2));
        Put(card.Dir, "aether/SAVES/MK-81020[U]/03/G000/G00001/DONE.TXT", [0x31]);
        Put(card.Dir, "aether/SAVES/MK-81020[U]/03/G000/G00002/RALLY_01.BUP", Bup("RALLY_01", fill: 3));   // no DONE.TXT
        Put(card.Dir, "aether/SAVES/MK-81020[U]/CART/BIG_SAVE.BUP", Bup("BIG_SAVE"));
        Put(card.Dir, "aether/SAVES/T-99999[J]/MYSTERY_1.BUP", Bup("MYSTERY_1"));
        Put(card.Dir, "aether/SAVES/_QUARANTINE/IMPORT/X.BUP", Bup("X"));
        Put(card.Dir, "aether/SAVES/IMPORT.TXT", [0x41]);

        var f = SaveBrowser.Read(new CardFs(card.Dir), db);
        Assert.Equal(["MK-81020[U]", "T-99999[J]"], f.Select(x => x.Folder));
        var rally = f[0];
        Assert.True(rally.Named);
        Assert.Equal(("81020", "Sega Rally Championship"), (rally.Key, rally.Title));
        Assert.Equal([0, 3], rally.Slots.Select(s => s.Slot));
        var s0 = rally.Slots[0];
        Assert.True(Assert.Single(s0.Sets).Current);                         // no generation: the folder is the set
        Assert.Equal("RALLY_01", s0.Sets[0].Files.Single().Record);
        Assert.Equal("COMMENT", s0.Sets[0].Files.Single().Comment);
        Assert.Equal(["BIG_SAVE.BUP"], s0.CartOnly.Select(x => x.Name));
        var s3 = rally.Slots[1];
        Assert.Equal(["Generation 2", "Generation 1"], s3.Sets.Select(s => s.Label));
        Assert.False(s3.Sets[0].Complete);
        Assert.True(s3.Sets[1].Current);                                     // the highest complete generation
        Assert.False(f[1].Named);
        Assert.Equal("MYSTERY_1", f[1].Title);
    }

    // ---------- the cheat editor ----------

    static CheatRecord Kai() => new(0x06000914, 0xC305, CheatPak.GMaster | CheatPak.GCwx, 0, 8,
    [
        new Cheat("INFINITE LIVES", CheatPak.COn, [(0x06001000 + 0x4000, 9, 0x01)]),
        new Cheat("PLAYER 1", CheatPak.CHeader, []),
        new Cheat("MAX MONEY", 0, [.. Enumerable.Range(0, 30).Select(i => ((uint)(0x06010000 + 2 * i), (ushort)0xFFFF, (byte)0x01))]),
    ]);

    [Theory]
    [InlineData(0x06010000u, 0x01, null)]
    [InlineData(0x06010001u, 0x03, null)]
    [InlineData(0x00200000u, 0x00, null)]
    [InlineData(0x06010001u, 0x01, "A 16-bit code needs an even address.")]
    [InlineData(0x06010000u, 0x02, "The type must be 00, 01, 03 or 0D.")]
    [InlineData(0x05000000u, 0x01, "Not game RAM: the address must be 06xxxxxx or 002xxxxx.")]
    [InlineData(0x06001000u, 0x01, "06000000-06002D47 is the BIOS and boot area.")]
    [InlineData(0x06002D48u, 0x01, null)]                 // 0.2: past the IGR stub it is the game's IP
    [InlineData(0x06002EB0u, 0x01, null)]                 // Panzer Dragoon Saga's bypass (USA/PAL)
    [InlineData(0x06003FFEu, 0x01, null)]
    [InlineData(0x06002D46u, 0x01, "That is the in-game reset and cheat area, not the game.")]
    [InlineData(0x06002600u, 0x01, "That is the in-game reset and cheat area, not the game.")]
    public void Codes_are_checked_as_the_console_checks_them(uint addr, byte cmd, string? why) =>
        Assert.Equal(why, CheatEditor.CodeProblem(addr, cmd));

    [Fact]
    public void A_required_cheat_is_never_switched_and_rides_with_any_other()
    {
        var r = new CheatRecord(0x06000914, 0xC305, CheatPak.GMaster | CheatPak.GCwx, 0x06002800, 8,
        [
            new Cheat("Required: bypass check", CheatPak.CReq, [(0x06002EB0, 9, 0x01)]),
            new Cheat("Infinite HP", 0, [(0x0604A6CC, 0x270F, 0x01)]),
        ]);
        Assert.False(r.Cheats[0].On);
        Assert.Equal(0, r.OnCount);
        Assert.Equal(0, CheatEditor.Active(r));
        Assert.Contains("Required", Assert.Throws<CheatEditException>(() => CheatEditor.Toggle(r, 0)).Message);
        r = CheatEditor.Toggle(r, 1);
        Assert.Equal(1, r.OnCount);
        Assert.Equal(2, CheatEditor.Active(r));
        var old = r with { Cheats = [r.Cheats[0] with { Flags = CheatPak.CReq | CheatPak.COn }, r.Cheats[1]] };
        var (m, fitted) = CheatPak.MergeRecord(old, r with { Cheats = [r.Cheats[0], r.Cheats[1] with { Flags = 0 }] });
        Assert.True(fitted);
        Assert.Equal(CheatPak.CReq, m.Cheats[0].Flags);
        Assert.Equal(CheatPak.COn, m.Cheats[1].Flags);
    }

    [Fact]
    public void The_editors_rules_cap_kais_read_only_cheats_names_and_the_last_code()
    {
        var r = Kai();
        Assert.Equal("30 - 1 = 29 slots left", CheatEditor.Slots(r));
        Assert.Contains("Not enough slots", Assert.Throws<CheatEditException>(() => CheatEditor.Toggle(r, 2)).Message);
        Assert.Contains("label row", Assert.Throws<CheatEditException>(() => CheatEditor.Toggle(r, 1)).Message);
        r = CheatEditor.Toggle(r, 0);
        Assert.Equal(0, CheatEditor.Active(r));
        r = CheatEditor.Toggle(r, 2);
        Assert.Equal("30 - 30 = 0 slots left", CheatEditor.Slots(r));
        Assert.Contains("read only", Assert.Throws<CheatEditException>(() => CheatEditor.Rename(r, 2, "X")).Message);
        Assert.Contains("read only", Assert.Throws<CheatEditException>(() => CheatEditor.Delete(r, 0)).Message);

        var code = CheatEditor.ParseCode("0601 0000:00FF:03", out var why);
        Assert.Null(why);
        Assert.Null(CheatEditor.ParseCode("06010001:00FF:01", out why));
        Assert.Equal("A 16-bit code needs an even address.", why);
        Assert.Null(CheatEditor.ParseCode("6010000:FF:1", out why));
        Assert.Contains("hex", why);
        Assert.Contains("only", Assert.Throws<CheatEditException>(() => CheatEditor.Add(r, "bad_name", code!.Value)).Message);
        r = CheatEditor.Add(r, "god mode  ", code!.Value);
        var added = r.Cheats[^1];
        Assert.Equal(("GOD MODE", CheatPak.CUser), (added.Name, added.Flags));                // starts off, user's own
        r = CheatEditor.PutCode(r, 3, 1, (0x06020000, 1, 0x01));                            // off: no slot needed
        r = CheatEditor.PutCode(r, 3, 0, (0x06020002, 2, 0x01));
        Assert.Equal([(0x06020002u, (ushort)2, (byte)0x01), (0x06020000u, (ushort)1, (byte)0x01)], r.Cheats[3].Codes);
        r = CheatEditor.DeleteCode(r, 3, 0);
        Assert.Contains("last code", Assert.Throws<CheatEditException>(() => CheatEditor.DeleteCode(r, 3, 0)).Message);
        r = CheatEditor.Rename(r, 3, "GOD");
        r = CheatEditor.Delete(r, 3);
        Assert.Equal(3, r.Cheats.Count);
        // a game with no record: the first cheat gives it Kai's default master
        var fresh = CheatEditor.Add(CheatEditor.Empty(), "A", (0x06010000, 1, 0x01));
        Assert.Equal((0x06000914u, (ushort)0xC305, (ushort)8), (fresh.MasterAddr, fresh.MasterValue, fresh.Cache4));
        Assert.Equal(CheatPak.GMaster | CheatPak.GCwx, fresh.Flags);
    }

    [Fact]
    public void Save_changes_writes_the_edited_games_cheats_keeping_every_other_record_and_the_date_and_undo_reverts()
    {
        using var card = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261127));
        var other = Kai() with { Cheats = [new Cheat("OTHER", 0, [(0x06030000, 1, 0x01)])] };
        byte[] pak = CheatPak.Write(new Dictionary<string, CheatRecord> { ["T-1"] = Kai(), ["T-2"] = other }, 20250101);
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK"), pak);

        var load = CardEditSession.Load(card.Dir, 20261127);
        Assert.False(CardEditSession.HasChanges(load));
        var h = new EditHistory();
        h.Push(load);
        load.CheatEdits["T-1"] = CheatEditor.Add(CardEditSession.CheatsOf(load, "T-1"), "NEW", (0x06010000, 1, 0x01));
        load.CheatEdits["T-9"] = CheatEditor.Empty();                               // opened, nothing added: no change
        Assert.Equal(["T-1"], CardEditSession.ChangedCheatKeys(load));
        h.Undo(load);
        Assert.False(CardEditSession.HasChanges(load));
        h.Redo(load);
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("cheat changes", StringComparison.Ordinal));
        CardEditSession.Apply(new CardFs(card.Dir), load, 20261127, null, CancellationToken.None);

        var back = File.ReadAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK"));
        Assert.Equal(20250101u, CommonHeader.Unpack(back).BuildDate);
        var recs = CheatPak.Read(back);
        Assert.Equal(["T-1", "T-2"], recs.Keys.Order());
        Assert.Equal("NEW", recs["T-1"].Cheats[^1].Name);
        Assert.Equal(CheatPak.EncodeRecord(other), CheatPak.EncodeRecord(recs["T-2"]));
        // the console's editor saved since the card was opened: its edits are never written over
        var stale = CardEditSession.Load(card.Dir, 20261127);
        stale.CheatEdits["T-2"] = CheatEditor.Toggle(CardEditSession.CheatsOf(stale, "T-2"), 0);
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK"), pak);
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new CardFs(card.Dir), stale, 20261127, null, CancellationToken.None));
        Assert.Equal(pak, File.ReadAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK")));
        stale.PendingRestoreRawFiles.Add(("/aether/CHEATS.PAK", pak));
        Assert.Contains(PreSaveChecks.Run(card.Dir, stale, null, long.MaxValue), p => p.Contains("both waiting", StringComparison.Ordinal));
        // an unreadable file stays read only: the save refuses to replace it
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK"), [1, 2, 3]);
        var bad = CardEditSession.Load(card.Dir, 20261127);
        Assert.Null(bad.CheatRecords);
        bad.CheatEdits["T-1"] = CheatEditor.Add(CheatEditor.Empty(), "X", (0x06010000, 1, 0x01));
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new CardFs(card.Dir), bad, 20261127, null, CancellationToken.None));
        Assert.Equal([1, 2, 3], File.ReadAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK")));
    }
}
