// Aether Card Manager, GPL-3.0-or-later.
// The online buckets (Core/Card/OnlineBuckets.cs): the detector on the three kinds (an Aether Online disc, a classic /
// NetLink disc, a plain disc), as a .cue (MODE1/2352) and as a .iso; the subfolder from the header (area codes, then the
// product code; Dragon's Dream's real header, GS-7114 with a blank or a "J" area, lands in Japan); membership by path,
// never by key (a retail and a patched copy of one key land in different places); the Gather wizard's grouping; and
// Save changes moving and copying through the same journaled, undoable path as the disc-set organize.
using System.Buffers.Binary;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Card;

public class OnlineBucketsTests
{
    static byte[] Ip(string product, string area, string title = "TEST GAME", string maker = "SEGA ENTERPRISES") =>
        SystemIdReader.Make(new Dictionary<string, string> { ["maker"] = maker, ["product"] = product, ["area"] = area, ["title"] = title, ["device"] = "CD-1/1" });

    static SystemId Sid(string product, string area) => SystemIdReader.Parse(Ip(product, area))!;

    static byte[] Rec(string name, int lba, int size, bool dir)
    {
        var n = Encoding.ASCII.GetBytes(name);
        var r = new byte[33 + n.Length + (n.Length + 1) % 2];
        r[0] = (byte)r.Length;
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(2), (uint)lba);
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(10), (uint)size);
        r[25] = (byte)(dir ? 2 : 0);
        r[32] = (byte)n.Length;
        n.CopyTo(r, 33);
        return r;
    }

    /// <summary>A 2048-byte-sector .iso: the System ID at sector 0, a PVD, and /XBAND/XBAND.BIN when `frontEnd`.</summary>
    static string Iso(string folder, string name, byte[] ip, bool frontEnd)
    {
        Directory.CreateDirectory(folder);
        var s = new byte[24 * 2048];
        ip.CopyTo(s, 0);
        var pvd = s.AsSpan(16 * 2048);
        pvd[0] = 1; "CD001"u8.CopyTo(pvd[1..]); pvd[6] = 1;
        Rec("\0", 18, 2048, true).CopyTo(pvd[156..]);
        byte[] root = [.. Rec("\0", 18, 2048, true), .. Rec("\u0001", 18, 2048, true),
                       .. (frontEnd ? Rec("XBAND", 19, 2048, true) : Rec("GAME.BIN;1", 20, 4, false))];
        root.CopyTo(s, 18 * 2048);
        byte[] xdir = [.. Rec("\0", 19, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec("XBAND.BIN;1", 20, 4, false)];
        if (frontEnd) xdir.CopyTo(s, 19 * 2048);
        string p = Path.Combine(folder, name);
        File.WriteAllBytes(p, s);
        return p;
    }

    /// <summary>OnlineDiscFixture's disc, with its Track 02 on disk too (so the .cue's files are all there).</summary>
    static string Cue(string folder, string stem, bool payload, byte[]? ip = null)
    {
        string cue = OnlineDiscFixture.Make(folder, stem, 0x1234ABCD, "SATURN BOMBERMAN", payload: payload, ip: ip);
        File.WriteAllBytes(Path.Combine(folder, stem + " (Track 02).bin"), new byte[2352]);
        return cue;
    }

    [Fact]
    public void A_disc_with_our_image_names_is_read_first_and_the_old_names_still_are()
    {
        using var t = new TempCard();
        string ours = OnlineDiscFixture.Make(Path.Combine(t.Dir, "n"), "New", 0x21, "NEW NAMES", front: "AETHER", image: "SB.BIN");
        string mixed = OnlineDiscFixture.Make(Path.Combine(t.Dir, "m"), "Mixed", 0x23, "MIXED", front: "XBAND", image: "SB.BIN");
        Assert.Equal(OnlineKind.AetherOnline, OnlineBuckets.Detect(ours));
        Assert.Equal((0x21u, "NEW NAMES"), OnlineIndex.ReadDisc(ours));
        Assert.Equal(OnlineKind.AetherOnline, OnlineBuckets.Detect(Cue(Path.Combine(t.Dir, "o"), "Old", payload: true)));
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(mixed));
        Assert.Null(OnlineIndex.ReadDisc(mixed));
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(OnlineDiscFixture.Make(Path.Combine(t.Dir, "e"), "Empty", 0x24, "E",
                                                                                  payload: false, front: "AETHER", image: "SB.BIN")));
    }

    [Fact]
    public void The_detector_tells_the_three_kinds_apart()
    {
        using var t = new TempCard();
        Assert.Equal(OnlineKind.AetherOnline, OnlineBuckets.Detect(Cue(Path.Combine(t.Dir, "a"), "Bomb", payload: true)));
        Assert.Equal(OnlineKind.Classic, OnlineBuckets.Detect(Cue(Path.Combine(t.Dir, "b"), "Bomb", payload: false)));
        Assert.Equal(OnlineKind.Classic, OnlineBuckets.Detect(Iso(Path.Combine(t.Dir, "c"), "duke.iso", Ip("MK-81071", "U"), frontEnd: true)));
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(Iso(Path.Combine(t.Dir, "d"), "plain.iso", Ip("MK-81071", "U"), frontEnd: false)));
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(Path.Combine(t.Dir, "missing.cue")));
        File.WriteAllBytes(Path.Combine(t.Dir, "junk.iso"), new byte[100]);
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(Path.Combine(t.Dir, "junk.iso")));
    }

    [Theory]
    [InlineData("GS-7114", "", BucketTarget.Japan)]          // Dragon's Dream as the user's untranslated copy reads
    [InlineData("GS-7114", "J", BucketTarget.Japan)]         // and as the T-EN builds read
    [InlineData("MK-81071", "U", BucketTarget.Usa)]
    [InlineData("MK-81218", "J", BucketTarget.Japan)]        // the area code wins over the maker's code
    [InlineData("GS-9100", "U", BucketTarget.Usa)]
    [InlineData("T-30306G", "JTUBKAEL", BucketTarget.Japan)] // several regions: T-nnnnnG is a Japanese release
    [InlineData("T-5023H", "JTUBKAEL", BucketTarget.Usa)]
    [InlineData("MK-81057", "", BucketTarget.Usa)]
    [InlineData("GS-7110", "JTUBKAEL", BucketTarget.Japan)]
    [InlineData("", "U", BucketTarget.Homebrew)]             // Coup, Utenyaa, the TDD test: no product code
    [InlineData("", "JTUE", BucketTarget.Homebrew)]
    [InlineData("SG0000000", "T", BucketTarget.Homebrew)]    // BattleCubes
    public void The_subfolder_comes_from_the_header(string product, string area, BucketTarget want) =>
        Assert.Equal(want, OnlineBuckets.Region(Sid(product, area)));

    [Fact]
    public void Dragons_Dream_with_its_real_header_goes_to_Japan_from_the_users_folder()
    {
        // Dragon's Dream (Japan) (Track 1).bin on the user's card reads maker SEGA ENTERPRISES, product GS-7114, area
        // blank (its T-EN builds: "J"); it has no /XBAND/, so only its "!_NETLINK..." folder brings it to the wizard
        using var t = new TempCard();
        var discs = new List<OnlineBuckets.Disc>
        {
            new("!_NETLINK DRAGONS DREAM/Dragon's Dream (Japan).cue", OnlineKind.None, Sid("GS-7114", "")),
            new("!_NETLINK DRAGONS DREAM - T-EN/T-EN 0.6/Dragon's Dream (Japan).cue", OnlineKind.None, Sid("GS-7114", "J")),
            new("!_NETLINK DRAGONS DREAM - T-EN/OLD/0.1/Dragon's Dream (Japan).cue", OnlineKind.None, Sid("GS-7114", "")),
        };
        foreach (var d in discs) Directory.CreateDirectory(Path.Combine(t.Dir, Path.GetDirectoryName(d.Path)!));
        var items = OnlineBuckets.Gather(t.Dir, discs);
        Assert.Equal(2, items.Count);
        Assert.All(items, i => Assert.Equal(BucketTarget.Japan, i.Target));
        Assert.Contains(items, i => i.From == "!_NETLINK DRAGONS DREAM" && i.Folder && i.Name == "NETLINK DRAGONS DREAM");
        Assert.Contains(items, i => i.From == "!_NETLINK DRAGONS DREAM - T-EN" && i.Folder && i.Discs == 2);
    }

    [Fact]
    public void Retail_codes_and_homebrew()
    {
        foreach (var c in new[] { "MK-81071", "GS-7114", "T-30306G", "T-5023H", "SG-7103", "HSS-0123", "610-6018" })
            Assert.True(OnlineBuckets.IsRetailCode(c), c);
        foreach (var c in new[] { "", "   ", "SG0000000", "HOMEBREW", "T-00000" })
            Assert.False(OnlineBuckets.IsRetailCode(c), c);
    }

    [Fact]
    public void A_bucket_is_its_path_never_its_key()
    {
        Assert.Equal(OnlineKind.Classic, OnlineBuckets.BucketOf("Classic Online/USA/Duke/Duke.cue"));
        Assert.Equal(OnlineKind.Classic, OnlineBuckets.BucketOf(OnlineBuckets.OldClassicFolder.ToLowerInvariant() + "/USA/Duke/Duke.cue"));
        Assert.Equal(OnlineKind.AetherOnline, OnlineBuckets.BucketOf("AetherOnlineGames/Bomb/Bomb.cue"));
        Assert.Equal(OnlineKind.None, OnlineBuckets.BucketOf("Saturn Bomberman (USA)/Saturn Bomberman (USA).cue"));
        Assert.Equal(OnlineKind.Homebrew, OnlineBuckets.BucketOf("Online Homebrew/Coup/game.cue"));
        Assert.Equal("Online Homebrew", OnlineBuckets.FolderOf(BucketTarget.Homebrew));
        Assert.Equal(OnlineKind.None, OnlineBuckets.BucketOf("Classic Online"));     // a loose file of that name at the root
        // the same key (a patched and a retail copy share MK-81070), two places: a card's rows sort by path
        var rows = new[] { "Classic Online/USA/Saturn Bomberman B6/SB.cue", "Saturn Bomberman (USA)/SB.cue" };
        Assert.Equal(1, rows.Count(p => OnlineBuckets.BucketOf(p) == OnlineKind.Classic));
    }

    [Fact]
    public void Gather_moves_a_uniform_folder_whole_and_splits_a_mixed_one()
    {
        using var t = new TempCard();
        var discs = new List<OnlineBuckets.Disc>
        {
            new("!_NETLINK COUP TEST/Coup 1.0/COUP.cue", OnlineKind.None, Sid("", "U")),
            new("!_NETLINK COUP TEST/Coup 2.0/game.cue", OnlineKind.None, Sid("", "JTUE")),
            new("!_NET LINK PATCHED_!/Japan/Decathlete for SegaNet (JP)/DECATHLETE.cue", OnlineKind.Classic, Sid("GS-7110", "JTUBKAEL")),
            new("!_NET LINK PATCHED_!/USA/Duke Nukem (USA)/DUKE.cue", OnlineKind.Classic, Sid("MK-81071", "U")),
            new("!_NET LINK PATCHED_!/USA/BattleCubes/BattleCubes.CUE", OnlineKind.Classic, Sid("SG0000000", "T")),
            new("Games/Duke Nukem 3D (USA)/Duke Nukem 3D (USA).cue", OnlineKind.Classic, Sid("MK-81071", "U")),
            new("Games/Daytona USA (USA)/Daytona USA (USA).cue", OnlineKind.None, Sid("MK-81200", "U")),
            new("Online Bomb/Bomb.cue", OnlineKind.AetherOnline, Sid("MK-81070", "U")),
            new("Classic Online/USA/Virtual-On/VO.cue", OnlineKind.Classic, Sid("MK-81072", "U")),   // in its bucket already
        };
        foreach (var d in discs) Directory.CreateDirectory(Path.Combine(t.Dir, Path.GetDirectoryName(d.Path)!));
        var items = OnlineBuckets.Gather(t.Dir, discs);
        Assert.Contains(items, i => i.From == "!_NETLINK COUP TEST" && i.Folder && i.Name == "NETLINK COUP TEST" && i.Target == BucketTarget.Homebrew && i.Discs == 2);
        // "Japan" would land as Classic Online/Japan/Japan: its game moves instead
        Assert.Contains(items, i => i.From == "!_NET LINK PATCHED_!/Japan/Decathlete for SegaNet (JP)" && i.Target == BucketTarget.Japan);
        Assert.Contains(items, i => i.From == "!_NET LINK PATCHED_!/USA/Duke Nukem (USA)" && i.Target == BucketTarget.Usa);
        Assert.Contains(items, i => i.From == "!_NET LINK PATCHED_!/USA/BattleCubes" && i.Target == BucketTarget.Homebrew);
        // outside the user's folders only the detected disc moves, never its plain neighbour
        Assert.Contains(items, i => i.From == "Games/Duke Nukem 3D (USA)" && i.Target == BucketTarget.Usa);
        Assert.DoesNotContain(items, i => i.From.StartsWith("Games/Daytona", StringComparison.Ordinal) || i.From == "Games");
        Assert.Contains(items, i => i.From == "Online Bomb" && i.Target == BucketTarget.AetherOnline);
        Assert.DoesNotContain(items, i => i.From.StartsWith("Classic Online", StringComparison.Ordinal));
        Assert.Equal(6, items.Count);
    }

    [Fact]
    public void A_uniform_folder_with_a_region_folder_inside_is_split()
    {
        using var t = new TempCard();
        var discs = new List<OnlineBuckets.Disc>
        {
            new("!_NET LINK PATCHED_!/USA/Duke Nukem (USA)/DUKE.cue", OnlineKind.Classic, Sid("MK-81071", "U")),
            new("!_NET LINK PATCHED_!/USA/Virtual-On/VO.cue", OnlineKind.Classic, Sid("MK-81072", "U")),
        };
        foreach (var d in discs) Directory.CreateDirectory(Path.Combine(t.Dir, Path.GetDirectoryName(d.Path)!));
        var items = OnlineBuckets.Gather(t.Dir, discs);
        Assert.Equal(["!_NET LINK PATCHED_!/USA/Duke Nukem (USA)", "!_NET LINK PATCHED_!/USA/Virtual-On"], items.Select(i => i.From).Order().ToList());
    }

    [Fact]
    public void Two_folders_of_one_name_get_two_names()
    {
        using var t = new TempCard();
        var discs = new List<OnlineBuckets.Disc>
        {
            new("!_NET LINK PATCHED_!/USA/Duke Nukem (USA)/DUKE.cue", OnlineKind.Classic, Sid("MK-81071", "U")),
            new("!_NET LINK PATCHED_!/USA/Other/O.cue", OnlineKind.Classic, Sid("MK-81072", "J")),
            new("!_NET LINK PATCHED_! V2/USA/Duke Nukem (USA)/DUKE.cue", OnlineKind.Classic, Sid("MK-81071", "U")),
            new("!_NET LINK PATCHED_! V2/USA/Other/O.cue", OnlineKind.Classic, Sid("MK-81072", "J")),
        };
        foreach (var d in discs) Directory.CreateDirectory(Path.Combine(t.Dir, Path.GetDirectoryName(d.Path)!));
        var items = OnlineBuckets.Gather(t.Dir, discs).Where(i => i.From.EndsWith("Duke Nukem (USA)", StringComparison.Ordinal)).ToList();
        Assert.Equal(["Duke Nukem (USA)", "Duke Nukem (USA) (2)"], items.Select(i => i.Name).Order().ToList());
    }

    [Fact]
    public void Planned_paths_follow_the_staged_moves()
    {
        var moves = new List<BucketMove>
        {
            new("!_NETLINK COUP TEST", "Classic Online/Homebrew/NETLINK COUP TEST", true),
            new("Loose/Duke.cue", "Classic Online/USA/Duke", false),
        };
        Assert.Equal("Classic Online/Homebrew/NETLINK COUP TEST/Coup 1.0/COUP.cue", OnlineBuckets.Planned("!_NETLINK COUP TEST/Coup 1.0/COUP.cue", moves));
        Assert.Equal("Classic Online/USA/Duke/Duke.cue", OnlineBuckets.Planned("Loose/Duke.cue", moves));
        Assert.Equal("Loose/Other.cue", OnlineBuckets.Planned("Loose/Other.cue", moves));
    }

    [Fact]
    public void A_card_with_the_old_classic_folder_name_is_renamed_to_Classic_Online_at_save()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Cue(Path.Combine(root, OnlineBuckets.OldClassicFolder, "USA", "Duke"), "Duke", payload: false, ip: Ip("MK-81071", "U"));
        var load = CardEditSession.Load(root, 20261217);
        Assert.Contains(new BucketMove(OnlineBuckets.OldClassicFolder, OnlineBuckets.ClassicFolder, true), load.BucketMoves);   // staged at Load
        Assert.True(Directory.Exists(Path.Combine(root, OnlineBuckets.OldClassicFolder)));                                      // nothing moved yet
        CardEditSession.Apply(new CardFs(root), load, 20261217, null, CancellationToken.None);
        Assert.True(File.Exists(Path.Combine(root, "Classic Online", "USA", "Duke", "Duke.cue")));
        Assert.False(Directory.Exists(Path.Combine(root, OnlineBuckets.OldClassicFolder)));
        Assert.Equal(OnlineBuckets.FolderArt(OnlineKind.Classic), File.ReadAllBytes(Path.Combine(root, "Classic Online", "FOLDER.PNG")));
        Assert.DoesNotContain(CardEditSession.Load(root, 20261217).BucketMoves, m => m.From == OnlineBuckets.OldClassicFolder);   // done once
    }

    static string NewCard(TempCard t)
    {
        Directory.CreateDirectory(Path.Combine(t.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(t.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261202));
        return t.Dir;
    }

    [Fact]
    public void Save_changes_moves_into_the_buckets_writes_their_art_and_ONLINE_IDX()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Iso(Path.Combine(root, "!_NETLINK COUP TEST", "Coup 1.0"), "COUP.iso", Ip("", "U", maker: "JO-ENGINE"), frontEnd: false);
        Iso(Path.Combine(root, "!_NETLINK COUP TEST", "Coup 2.0"), "game.iso", Ip("", "JTUE", maker: "JO-ENGINE"), frontEnd: false);
        Cue(Path.Combine(root, "Duke"), "Duke", payload: false, ip: Ip("MK-81071", "U"));
        Cue(Path.Combine(root, "Games", "Bomb"), "Bomb", payload: true, ip: Ip("MK-81070", "U"));
        Iso(Path.Combine(root, "Games", "Daytona"), "Daytona.iso", Ip("MK-81200", "U"), frontEnd: false);
        File.WriteAllText(Path.Combine(root, "aether", "FAVS.TXT"), "Duke/Duke.cue\n");

        var load = CardEditSession.Load(root, 20261202);
        Assert.Contains(load.Rows, r => r.Path == "Duke/Duke.cue" && r.Favorite);
        var discs = load.Rows.Select(r => new OnlineBuckets.Disc(r.Path, OnlineBuckets.Detect(Path.Combine(root, r.Path)), r.Sid)).ToList();
        var items = OnlineBuckets.Gather(root, discs);
        Assert.Equal(3, items.Count);
        foreach (var i in items)
            load.BucketMoves.Add(new BucketMove(i.From, OnlineBuckets.FolderOf(i.Target) + "/" + i.Name, i.Folder));
        Assert.True(CardEditSession.HasChanges(load));
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("MOVED on the card", StringComparison.Ordinal));
        Assert.Empty(Core.Card.PreSaveChecks.Run(root, load, null, long.MaxValue));
        // nothing moved yet
        Assert.True(Directory.Exists(Path.Combine(root, "Duke")));

        var report = CardEditSession.Apply(new CardFs(root), load, 20261202, null, CancellationToken.None);
        Assert.Contains(report.Steps, s => s.StartsWith("MOVED:", StringComparison.Ordinal));
        Assert.True(File.Exists(Path.Combine(root, "Online Homebrew", "NETLINK COUP TEST", "Coup 1.0", "COUP.iso")));
        Assert.Equal(OnlineBuckets.FolderArt(OnlineKind.Homebrew), File.ReadAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG")));
        Assert.True(File.Exists(Path.Combine(root, "Classic Online", "USA", "Duke", "Duke.cue")));
        Assert.True(File.Exists(Path.Combine(root, "AetherOnlineGames", "Bomb", "Bomb.cue")));
        Assert.True(File.Exists(Path.Combine(root, "Games", "Daytona", "Daytona.iso")));          // not online: left alone
        Assert.False(Directory.Exists(Path.Combine(root, "!_NETLINK COUP TEST")));
        Assert.Equal(OnlineBuckets.FolderArt(OnlineKind.Classic), File.ReadAllBytes(Path.Combine(root, "Classic Online", "FOLDER.PNG")));
        Assert.Equal(OnlineBuckets.FolderArt(OnlineKind.AetherOnline), File.ReadAllBytes(Path.Combine(root, "AetherOnlineGames", "FOLDER.PNG")));
        Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
        Assert.Equal("Classic Online/USA/Duke/Duke.cue\n", File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT")));  // the favorite followed
        Assert.Contains("AetherOnlineGames/Bomb/", File.ReadAllText(Path.Combine(root, "aether", OnlineIndex.Name)));
        var again = CardEditSession.Load(root, 20261202);
        Assert.Contains(again.Rows, r => r.Path == "Classic Online/USA/Duke/Duke.cue" && r.Favorite);
    }

    [Fact]
    public void An_add_copies_from_the_PC_and_a_failure_puts_every_move_back()
    {
        using var t = new TempCard();
        using var pc = new TempCard();
        string root = NewCard(t);
        Cue(Path.Combine(root, "Duke"), "Duke", payload: false, ip: Ip("MK-81071", "U"));
        string src = Cue(Path.Combine(pc.Dir, "Winter Heat W17"), "Winter Heat W17", payload: false, ip: Ip("MK-81129", "JTUBKAEL"));
        string homebrew = Iso(Path.Combine(pc.Dir, "Coup"), "game.iso", Ip("", "U"), frontEnd: false);

        var load = CardEditSession.Load(root, 20261202);
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var add = OnlineBuckets.MakeAdd(root, src, null, taken, out var why);
        Assert.Null(why);
        Assert.Equal("Classic Online/USA/Winter Heat W17", add!.To);
        Assert.Equal(OnlineKind.Classic, add.Kind);
        var add2 = OnlineBuckets.MakeAdd(root, homebrew, null, taken, out _);
        Assert.Equal("Online Homebrew/Coup", add2!.To);
        Assert.Null(OnlineBuckets.MakeAdd(root, Path.Combine(pc.Dir, "x.bin"), null, taken, out var no));
        Assert.NotNull(no);

        // a failure: the second add's source goes before the save, so its copy fails after the move and the first add
        load.BucketMoves.Add(OnlineBuckets.MoveFor("Duke/Duke.cue", true, "Classic Online/USA"));
        load.PendingAdds.Add(add);
        load.PendingAdds.Add(add2 with { Source = Path.Combine(pc.Dir, "gone.iso") });
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new CardFs(root), load, 20261202, null, CancellationToken.None));
        Assert.True(File.Exists(Path.Combine(root, "Duke", "Duke.cue")));
        Assert.False(Directory.Exists(Path.Combine(root, "Classic Online")));
        Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));

        load.PendingAdds.RemoveAt(1);
        CardEditSession.Apply(new CardFs(root), load, 20261202, null, CancellationToken.None);
        foreach (var f in Directory.GetFiles(Path.GetDirectoryName(src)!))
            Assert.Equal(File.ReadAllBytes(f), File.ReadAllBytes(Path.Combine(root, "Classic Online", "USA", "Winter Heat W17", Path.GetFileName(f))));
        Assert.True(File.Exists(Path.Combine(root, "Classic Online", "USA", "Duke", "Duke.cue")));
        Assert.True(File.Exists(src));                                                           // a copy: the PC keeps it
    }

    [Fact]
    public void A_move_that_would_not_work_is_refused_before_anything_moves()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Cue(Path.Combine(root, "Duke"), "Duke", payload: false, ip: Ip("MK-81071", "U"));
        Directory.CreateDirectory(Path.Combine(root, "Classic Online", "USA", "Duke"));
        var load = CardEditSession.Load(root, 20261202);
        load.BucketMoves.Add(new BucketMove("Duke", "Classic Online/USA/Duke", true));
        var problems = Core.Card.PreSaveChecks.Run(root, load, null, long.MaxValue);
        Assert.Contains(problems, p => p.Contains("already exists", StringComparison.Ordinal));
        var plan = OnlineBuckets.Plan(root, [new BucketMove("Duke", "A/B/C/D/E/F/G/H/Duke", true)]);
        Assert.Contains(plan.Errors, e => e.Contains("folders deep", StringComparison.Ordinal));
    }

    [Fact]
    public void Undo_takes_back_a_staged_move_and_add()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Cue(Path.Combine(root, "Duke"), "Duke", payload: false, ip: Ip("MK-81071", "U"));
        var load = CardEditSession.Load(root, 20261202);
        var h = new EditHistory();
        h.Push(load);
        load.BucketMoves.Add(new BucketMove("Duke", "Classic Online/USA/Duke", true));
        load.PendingAdds.Add(new PendingAdd("C:/x.iso", "Classic Online/USA/X", "X", OnlineKind.Classic, 1));
        Assert.True(h.Undo(load));
        Assert.Empty(load.BucketMoves);
        Assert.Empty(load.PendingAdds);
        Assert.False(CardEditSession.HasChanges(load));
        Assert.True(h.Redo(load));
        Assert.Single(load.BucketMoves);
    }

    [Fact]
    public void The_folder_art_is_embedded_and_square()
    {
        foreach (var k in new[] { OnlineKind.Classic, OnlineKind.AetherOnline, OnlineKind.Homebrew })
        {
            var png = OnlineBuckets.FolderArt(k);
            Assert.Equal(0x89, png[0]);
            Assert.Equal(160, BinaryPrimitives.ReadInt32BigEndian(png.AsSpan(16)));
            Assert.Equal(160, BinaryPrimitives.ReadInt32BigEndian(png.AsSpan(20)));
            // a flat field inside the frame, no centre glow (quantized, it read as a dark disc behind the mark): the
            // column 14 px in, top to bottom, is the corner's colour
            var img = Core.Art.RgbaImage.Decode(png);
            uint Px(int x, int y) => BinaryPrimitives.ReadUInt32LittleEndian(img.Rgba.AsSpan((y * img.W + x) * 4));
            for (int y = 14; y < 146; y++) Assert.Equal(Px(14, 14), Px(14, y));
        }
    }

    [Fact]
    public void The_old_homebrew_folder_moves_into_Online_Homebrew()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Assert.Empty(OnlineBuckets.MigrationMoves(root));
        Iso(Path.Combine(root, OnlineBuckets.OldClassicFolder, "Homebrew", "Coup"), "game.iso", Ip("", "U"), frontEnd: false);
        Iso(Path.Combine(root, OnlineBuckets.OldClassicFolder, "Homebrew"), "loose.iso", Ip("", "U"), frontEnd: false);
        Assert.Equal([new BucketMove(OnlineBuckets.OldClassicFolder + "/Homebrew", "Online Homebrew", true)], OnlineBuckets.MigrationMoves(root));

        // Online Homebrew there already (with a Coup of its own): each thing moves in beside it
        Iso(Path.Combine(root, "Online Homebrew", "Coup"), "game.iso", Ip("", "U"), frontEnd: false);
        var moves = OnlineBuckets.MigrationMoves(root);
        Assert.Equal([new BucketMove(OnlineBuckets.OldClassicFolder + "/Homebrew/Coup", "Online Homebrew/Coup (2)", true),
                      new BucketMove(OnlineBuckets.OldClassicFolder + "/Homebrew/loose.iso", "Online Homebrew/loose", false)], moves);
        var load = CardEditSession.Load(root, 20261203);
        load.BucketMoves.AddRange(moves);
        Assert.Empty(Core.Card.PreSaveChecks.Run(root, load, null, long.MaxValue));
        CardEditSession.Apply(new CardFs(root), load, 20261203, null, CancellationToken.None);
        Assert.True(File.Exists(Path.Combine(root, "Online Homebrew", "Coup (2)", "game.iso")));
        Assert.True(File.Exists(Path.Combine(root, "Online Homebrew", "loose", "loose.iso")));
        Assert.True(File.Exists(Path.Combine(root, "Online Homebrew", "FOLDER.PNG")));
        Assert.Empty(Directory.EnumerateFiles(Path.Combine(root, OnlineBuckets.OldClassicFolder, "Homebrew"), "*", SearchOption.AllDirectories));
    }

    [Fact]
    public void An_old_generated_folder_logo_is_replaced_and_a_custom_one_left_alone()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        // two logos we "shipped earlier", registered as old art for this test only (no git history needed)
        byte[] oldX = [0x89, (byte)'P', (byte)'N', (byte)'G', 1, 2, 3], oldH = [0x89, (byte)'P', (byte)'N', (byte)'G', 4, 5, 6];
        static string Sha(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(b));
        var keepX = OnlineBuckets.OldFolderArt[OnlineKind.Classic];
        var keepH = OnlineBuckets.OldFolderArt[OnlineKind.Homebrew];
        OnlineBuckets.OldFolderArt[OnlineKind.Classic] = [.. keepX, Sha(oldX)];
        OnlineBuckets.OldFolderArt[OnlineKind.Homebrew] = [.. keepH, Sha(oldH)];
        try { Check(root, oldX, oldH); }
        finally { OnlineBuckets.OldFolderArt[OnlineKind.Classic] = keepX; OnlineBuckets.OldFolderArt[OnlineKind.Homebrew] = keepH; }
    }

    static void Check(string root, byte[] oldX, byte[] oldH)
    {
        byte[] mine = [.. oldH, 1];                                          // the user's own (one byte off ours)
        Directory.CreateDirectory(Path.Combine(root, "Classic Online"));
        Directory.CreateDirectory(Path.Combine(root, "Online Homebrew"));
        Directory.CreateDirectory(Path.Combine(root, "AetherOnlineGames"));
        File.WriteAllBytes(Path.Combine(root, "Classic Online", "FOLDER.PNG"), oldX);
        File.WriteAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG"), mine);
        File.WriteAllBytes(Path.Combine(root, "AetherOnlineGames", "FOLDER.PNG"), OnlineBuckets.FolderArt(OnlineKind.AetherOnline));   // current

        var load = CardEditSession.Load(root, 20261203);
        Assert.Equal([OnlineKind.Classic], load.StaleBucketArt);
        Assert.True(CardEditSession.HasChanges(load));                       // staged: Save changes writes it
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("/Classic Online", StringComparison.Ordinal) && d.Contains("FOLDER.PNG", StringComparison.Ordinal));
        Assert.Equal(oldX, File.ReadAllBytes(Path.Combine(root, "Classic Online", "FOLDER.PNG")));   // nothing written yet
        var report = CardEditSession.Apply(new CardFs(root), load, 20261203, null, CancellationToken.None);
        Assert.Contains("FOLDER ART: /Classic Online (updated)", report.Steps);
        Assert.Equal(OnlineBuckets.FolderArt(OnlineKind.Classic), File.ReadAllBytes(Path.Combine(root, "Classic Online", "FOLDER.PNG")));
        Assert.Equal(mine, File.ReadAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG")));
        Assert.Empty(CardEditSession.Load(root, 20261203).StaleBucketArt);

        // the user swapped in their own logo after the card was opened: the save leaves it
        File.WriteAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG"), oldH);
        var again = CardEditSession.Load(root, 20261203);
        Assert.Equal([OnlineKind.Homebrew], again.StaleBucketArt);
        File.WriteAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG"), mine);
        CardEditSession.Apply(new CardFs(root), again, 20261203, null, CancellationToken.None);
        Assert.Equal(mine, File.ReadAllBytes(Path.Combine(root, "Online Homebrew", "FOLDER.PNG")));
    }
}
