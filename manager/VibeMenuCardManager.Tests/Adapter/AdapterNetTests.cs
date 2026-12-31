// Aether Card Manager, GPL-3.0-or-later.
// Handing the full firmware to the adapter's first program: in pieces, from where the adapter says, and never past its no.
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public class AdapterNetTests
{
    public static FullFirmware Full(int size, string project = "aether-wifi-adapter", string? signedFor = null)
    {
        var b = new byte[size];
        new Random(2).NextBytes(b);
        b[0] = 0xE9;
        b.AsSpan(80, 32).Clear();
        Encoding.ASCII.GetBytes(project).CopyTo(b, 80);
        SHA256.HashData(b.AsSpan(0, size - 32)).CopyTo(b, size - 32);
        return FullFirmware.Open(Encoding.ASCII.GetBytes($"aether-adapter-channel 1\nversion = 0.1.2\nproject = {signedFor ?? project}\n"), b) ?? throw new InvalidOperationException("full");
    }

    /// <summary>The program's upload as door_web.c does it: a piece only counts at the place it is waiting for.</summary>
    sealed class Door(int size) : HttpMessageHandler
    {
        public readonly List<string> Asked = [];
        public readonly byte[] Got = new byte[size];
        public long Have;
        public int Lose, Half;
        public string? SaysNo;
        bool _signed;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage q, CancellationToken ct)
        {
            Assert.Equal("1", q.Headers.GetValues("X-Aether").Single());
            string p = q.RequestUri!.PathAndQuery;
            Asked.Add(p);
            var b = await q.Content!.ReadAsByteArrayAsync(ct);
            if (p == "/api/signed") { _signed = SaysNo == null; return Say(_signed, SaysNo ?? ""); }
            Assert.True(_signed);
            Assert.InRange(b.Length, 1, 32768);
            if (Lose > 0) { Lose--; throw new HttpRequestException("lost"); }
            if (long.Parse(p.Split("off=")[1]) == Have)
            {
                int n = Half > 0 ? b.Length / 2 : b.Length;
                if (Half > 0) Half--;
                b.AsSpan(0, n).CopyTo(Got.AsSpan((int)Have));
                Have += n;
            }
            return Say(true, Have == size ? "done" : "");
        }
        HttpResponseMessage Say(bool ok, string msg) =>
            new(HttpStatusCode.OK) { Content = new StringContent($"{{\"ok\":{(ok ? "true" : "false")},\"have\":{Have},\"total\":{size},\"msg\":\"{msg}\"}}") };
    }

    static async Task<(string? No, List<long> At)> Give(Door d, FullFirmware f)
    {
        var at = new List<long>();
        using var http = new HttpClient(d);
        return (await new AdapterNet(http).Give("192.0.2.7", f, at.Add, default), at);
    }

    [Fact]
    public async Task Goes_over_whole_in_pieces()
    {
        var f = Full(70_000);
        var d = new Door(70_000);
        var (no, at) = await Give(d, f);
        Assert.Null(no);
        Assert.Equal(f.Image, d.Got);
        Assert.Equal([32768, 65536, 70_000], at);
        Assert.Equal("/api/signed", d.Asked[0]);
        Assert.Equal(4, d.Asked.Count);
    }

    [Fact]
    public async Task Goes_on_where_the_adapter_says_after_a_lost_and_a_half_piece()
    {
        var f = Full(70_000);
        var d = new Door(70_000) { Lose = 2, Half = 1 };
        Assert.Null((await Give(d, f)).No);
        Assert.Equal(f.Image, d.Got);
    }

    [Fact]
    public async Task The_adapters_no_is_passed_on_and_nothing_is_sent()
    {
        var d = new Door(70_000) { SaysNo = "This file is not for this adapter." };
        Assert.Equal("This file is not for this adapter.", (await Give(d, Full(70_000))).No);
        Assert.Single(d.Asked);
    }

    [Fact]
    public void A_damaged_firmware_is_not_offered()
    {
        var f = Full(70_000);
        f.Image[5000] ^= 1;
        Assert.Null(FullFirmware.Open(f.Signed, f.Image));
    }
}
