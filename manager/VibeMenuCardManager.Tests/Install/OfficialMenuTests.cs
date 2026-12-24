// Aether Card Manager, GPL-3.0-or-later.
// The official Satiator menu, only when a card has no /menu.bin: the pinned zip is downloaded (a fake HTTP client here,
// never the network), both hashes checked, and menu.bin written in the install's own transaction (undone with it). An
// existing /menu.bin, whatever it holds, is never fetched over, written, renamed or deleted.
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Install;

public class OfficialMenuTests
{
    const string Stamp = "20261217-140000";
    static readonly byte[] Bin = [.. "a stand-in for the official menu.bin"u8, .. new byte[100]];

    static string Hex(byte[] b) => Convert.ToHexStringLower(SHA256.HashData(b));

    internal static byte[] Zip(params (string Name, byte[] Data)[] entries)
    {
        using var ms = new MemoryStream();
        using (var z = new ZipArchive(ms, ZipArchiveMode.Create, leaveOpen: true))
            foreach (var (n, d) in entries)
                using (var s = z.CreateEntry(n).Open()) s.Write(d);
        return ms.ToArray();
    }

    /// <summary>A pin for a fake zip (the real menu.bin is never in the repo).</summary>
    internal static OfficialMenu PinFor(byte[] zip, byte[] bin) => new("https://menu.example/satiator_menu.zip", Hex(zip), Hex(bin), 71);

    static FakeHttp Web(byte[] zip) => new(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(zip) });

    [Fact]
    public void The_pinned_menu_is_v71_from_info_satiator_net()
    {
        Assert.Equal("https://info.satiator.net/menu/satiator_menu000071.zip", OfficialMenu.Pinned.Url);
        Assert.Equal("2f94875f6dd87c6774fb83cbb80fb84d24a26839f28e2f21c5ad54c91bc3710b", OfficialMenu.Pinned.ZipSha256);
        Assert.Equal("860053b144984a008aa272847c4c2dcb14d140a72b6cb5957689e164cd9607e9", OfficialMenu.Pinned.BinSha256);
        Assert.Equal(71, OfficialMenu.Pinned.Version);
    }

    [Fact]
    public async Task Fetch_checks_both_hashes_and_returns_menu_bin()
    {
        byte[] zip = Zip(("menu.bin", Bin));
        var web = Web(zip);
        Assert.Equal(Bin, await PinFor(zip, Bin).FetchAsync(new HttpClient(web)));
        Assert.Equal(["https://menu.example/satiator_menu.zip"], web.Asked);
    }

    [Fact]
    public async Task Fetch_refuses_a_zip_or_a_menu_bin_with_another_hash()
    {
        byte[] zip = Zip(("menu.bin", Bin));
        var badZip = PinFor(zip, Bin) with { ZipSha256 = new string('0', 64) };
        Assert.Contains("zip", (await Assert.ThrowsAsync<OfficialMenuException>(() => badZip.FetchAsync(new HttpClient(Web(zip))))).Message);
        var badBin = PinFor(zip, Bin) with { BinSha256 = new string('0', 64) };
        Assert.Contains("menu.bin", (await Assert.ThrowsAsync<OfficialMenuException>(() => badBin.FetchAsync(new HttpClient(Web(zip))))).Message);
    }

    [Fact]
    public async Task Fetch_refuses_a_zip_without_exactly_one_menu_bin_and_a_failed_download()
    {
        byte[] none = Zip(("readme.txt", Bin));
        await Assert.ThrowsAsync<OfficialMenuException>(() => PinFor(none, Bin).FetchAsync(new HttpClient(Web(none))));
        byte[] two = Zip(("menu.bin", Bin), ("x/MENU.BIN", Bin));
        await Assert.ThrowsAsync<OfficialMenuException>(() => PinFor(two, Bin).FetchAsync(new HttpClient(Web(two))));
        var gone = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.NotFound));
        await Assert.ThrowsAsync<OfficialMenuException>(() => PinFor(none, Bin).FetchAsync(new HttpClient(gone)));
        var offline = new FakeHttp(_ => throw new HttpRequestException("offline"));
        await Assert.ThrowsAsync<OfficialMenuException>(() => PinFor(none, Bin).FetchAsync(new HttpClient(offline)));
    }

    [Fact]
    public void What_is_at_menu_bin_is_recognised_by_its_hash()
    {
        using var t = new TempCard();
        Assert.Equal(MenuBinKind.Missing, OfficialMenu.Pinned.Kind(t.Dir));
        File.WriteAllBytes(Path.Combine(t.Dir, "menu.bin"), Bin);
        Assert.Equal(MenuBinKind.Other, OfficialMenu.Pinned.Kind(t.Dir));
        Assert.Equal(MenuBinKind.Official, (OfficialMenu.Pinned with { BinSha256 = Hex(Bin) }).Kind(t.Dir));
    }

    static (TempCard T, InstallSources Src, string Target) Setup(MenuMode mode, bool menuBinOnCard, byte[]? onCard = null)
    {
        var (t, src, target) = InstallCheck.Realize("fresh");
        File.WriteAllBytes(src.Iso, MenuImages.Aether("Aether 0.3 new"));
        string staged = Path.Combine(t.Dir, "verified-menu.bin");
        File.WriteAllBytes(staged, Bin);
        if (menuBinOnCard) File.WriteAllBytes(Path.Combine(target, "menu.bin"), onCard ?? "somebody's own menu"u8.ToArray());
        else File.Delete(Path.Combine(target, "menu.bin"));
        return (t, src with { Mode = mode, MenuBin = staged, MenuBinSha256 = Hex(Bin) }, target);
    }

    /// <summary>What a card may hold at /menu.bin: another menu, an older official menu, an empty file, the pinned
    /// menu itself.</summary>
    static readonly byte[][] OnCard = ["somebody's own menu"u8.ToArray(), [.. "the official menu, an older version"u8, .. new byte[4000]], [], Bin];

    public static IEnumerable<object[]> AnyMenuBinInBothModes() =>
        from mode in new[] { MenuMode.Main, MenuMode.OtherMenu } from i in Enumerable.Range(0, OnCard.Length) select new object[] { mode, i };

    [Theory]
    [InlineData(MenuMode.Main)]
    [InlineData(MenuMode.OtherMenu)]
    public void An_absent_menu_bin_is_written_in_the_install(MenuMode mode)
    {
        var (t, src, target) = Setup(mode, menuBinOnCard: false);
        using (t)
        {
            var r = Installer.Install(target, src, Stamp);
            Assert.Equal(Bin, File.ReadAllBytes(Path.Combine(target, "menu.bin")));
            Assert.True(r.MenuBinWritten);
            Assert.False(r.MenuBinPresent);
            Assert.DoesNotContain(Directory.EnumerateFiles(target), f => f.EndsWith(Installer.StageSuffix));
        }
    }

    // the same bytes, the same file (its time is not the install's), no copy beside it: in both modes, the verified
    // official menu in hand
    [Theory]
    [MemberData(nameof(AnyMenuBinInBothModes))]
    public void A_menu_bin_on_the_card_is_never_written_whatever_it_holds(MenuMode mode, int which)
    {
        var (t, src, target) = Setup(mode, menuBinOnCard: true, OnCard[which]);
        using (t)
        {
            string menu = Path.Combine(target, "menu.bin");
            var written = new DateTime(2021, 3, 4, 5, 6, 8, DateTimeKind.Utc);
            File.SetLastWriteTimeUtc(menu, written);
            var r = Installer.Install(target, src, Stamp);
            Assert.Equal(OnCard[which], File.ReadAllBytes(menu));
            Assert.Equal(written, File.GetLastWriteTimeUtc(menu));
            Assert.False(r.MenuBinWritten);
            Assert.True(r.MenuBinPresent);
            Assert.DoesNotContain("menu.bin", r.Copied);
            Assert.DoesNotContain(Directory.EnumerateFiles(target), f => Path.GetFileName(f).StartsWith("menu.bin.", StringComparison.OrdinalIgnoreCase));
            Assert.Equal(mode, MenuImage.Mode(target));
        }
    }

    [Fact]
    public void A_staged_menu_bin_with_another_hash_fails_the_install_with_nothing_written()
    {
        var (t, src, target) = Setup(MenuMode.Main, menuBinOnCard: false);
        using (t)
        {
            var before = InstallCheck.CardTree(t);
            var e = Assert.Throws<InstallException>(() => Installer.Install(target, src with { MenuBinSha256 = new string('0', 64) }, Stamp));
            Assert.Contains("menu.bin", e.Message);
            Assert.Empty(InstallCheck.Diff(InstallCheck.CardTree(t), before));
        }
    }

    [Fact]
    public void A_failure_at_any_rename_undoes_the_new_menu_bin_too()
    {
        int renames;
        {
            var (t, src, target) = Setup(MenuMode.Main, menuBinOnCard: false);
            using (t) renames = Installer.Install(target, src, Stamp).Renames;
        }
        for (int k = 1; k <= renames; k++)
        {
            var (t, src, target) = Setup(MenuMode.Main, menuBinOnCard: false);
            using (t)
            {
                var before = InstallCheck.CardTree(t);
                int n = 0;
                var inst = new Installer { BeforeRename = (_, _) => { if (++n == k) throw new IOException($"injected at rename {k}"); } };
                Assert.StartsWith("install failed, card restored", Assert.Throws<InstallException>(() => inst.Run(target, src, Stamp)).Message);
                Assert.False(File.Exists(Path.Combine(target, "menu.bin")), $"rename {k} of {renames}");
                var bad = InstallCheck.Diff(InstallCheck.CardTree(t), before);
                Assert.True(bad.Count == 0, $"rename {k} of {renames}: " + string.Join("; ", bad));
            }
        }
    }

    [Fact]
    public void The_menu_bin_check_still_stops_an_install_that_wrote_it_when_it_then_changes()
    {
        var (t, src, target) = Setup(MenuMode.Main, menuBinOnCard: false);
        using (t)
        {
            var inst = new Installer { AfterCommit = () => File.WriteAllText(Path.Combine(target, "menu.bin"), "changed") };
            Assert.Contains("menu.bin changed", Assert.Throws<InstallException>(() => inst.Run(target, src, Stamp)).Message);
        }
    }
}
