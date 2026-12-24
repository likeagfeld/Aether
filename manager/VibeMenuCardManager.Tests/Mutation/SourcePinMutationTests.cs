// VibeMenu Card Manager, GPL-3.0-or-later.
// the source-drift comparator must go GREEN on the pinned sources and RED on one changed byte.
using System.Security.Cryptography;
using VibeMenuCardManager.Tests.Saves;

namespace VibeMenuCardManager.Tests.Mutation;

public class SourcePinMutationTests
{
    static string[] Pin() => File.ReadAllLines(Repo.P("manager/golden/sources.txt"));

    static int Git(out string stdout, params string[] args)
    {
        var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("git", ["-C", Repo.Root, .. args])
            { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false })!;   // stderr: a line at most
        using var m = new MemoryStream();
        p.StandardOutput.BaseStream.CopyTo(m);
        p.WaitForExit();
        stdout = System.Text.Encoding.Latin1.GetString(m.ToArray());
        return p.ExitCode;
    }

    /// <summary>Positive control: the pin's own sources, as git stores them, match sources.txt, and one changed byte in
    /// such a copy is named. The copies come from the pinned commit where the checkout has it; the published history
    /// does not (it was cut after the pin), so there they come from HEAD, whose copies are the pinned ones while
    /// The_console_imports_sources_are_still_the_pinned_ones passes. run_golden.sh's own extract
    /// (manager/golden/out/src, gitignored) is no longer needed: this test ran on no runner while it was.</summary>
    [Fact]
    public void The_archived_pin_sources_match_sources_txt()
    {
        var pin = Pin();
        string sha = pin.Single(l => l.StartsWith("pinned ", StringComparison.Ordinal)).Split(' ')[1];
        string rev = Git(out _, "cat-file", "-e", $"{sha}^{{commit}}") == 0 ? sha : "HEAD";
        using var t = new TempCard();
        string first = "";
        foreach (var l in pin.Where(l => l.Length > 65 && !l.StartsWith('#')))
        {
            string rel = l[65..], dst = Path.Combine(t.Dir, rel.Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
            Assert.True(Git(out var body, "show", $"{rev}:{rel}") == 0, $"git show {rev}:{rel} failed");
            File.WriteAllBytes(dst, System.Text.Encoding.Latin1.GetBytes(body));
            if (first == "") first = rel;
        }
        Assert.NotEqual("", first);
        Assert.Empty(SaveImporterGoldenTests.SourceDrift(t.Dir, pin));
        File.AppendAllText(Path.Combine(t.Dir, first.Replace('/', Path.DirectorySeparatorChar)), "/* one more line */\n");
        Assert.Equal([$"{first}: differs from the pin"], SaveImporterGoldenTests.SourceDrift(t.Dir, pin));
    }

    [Fact]
    public void One_changed_byte_and_one_missing_file_are_caught()
    {
        using var t = new TempCard();
        var a = Path.Combine(t.Dir, "menu", "a.c");
        Directory.CreateDirectory(Path.GetDirectoryName(a)!);
        File.WriteAllText(a, "int x;\r\n");                           // CRLF checkout: hashed as LF
        string sha = Convert.ToHexStringLower(SHA256.HashData("int x;\n"u8));
        string[] pin = ["pinned 0000000", $"{sha} menu/a.c", $"{sha} menu/b.c"];
        Assert.Equal(["menu/b.c: missing"], SaveImporterGoldenTests.SourceDrift(t.Dir, pin));
        // a lone CR is a change, not a line ending: stripping every CR would turn this
        // into "int x;\n" -- the pinned text -- and miss it; only a CR before an LF may be dropped
        File.WriteAllText(a, "i\rnt x;\n");
        Assert.Contains("menu/a.c: differs from the pin", SaveImporterGoldenTests.SourceDrift(t.Dir, pin));
        File.WriteAllText(a, "int y;\n");
        Assert.Contains("menu/a.c: differs from the pin", SaveImporterGoldenTests.SourceDrift(t.Dir, pin));
    }
}
