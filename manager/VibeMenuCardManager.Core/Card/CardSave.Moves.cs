// Aether Card Manager, GPL-3.0-or-later.
// Save changes: what moves games on the card or copies them there. It runs first: the files written later name the new places.
using System.Text;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave
{
    void MoveDiscSets()
    {
        // The journal must be on the card from before the first move until after the last write: the next save undoes a
        // cut-off one by it.
        if (load.PendingRecovery != null) PutBackCutOffOrganize(load.PendingRecovery);
        else if (CardEditSession.Moves(load)) MoveFiles();
    }

    void PutBackCutOffOrganize(List<MoveStep> journal)
    {
        if (CardEditSession.Moves(load)) throw new IOException("an earlier organize was cut off: save once to put it back, then organize again");
        var rec = DiscSetOrganizer.Recovery(fs.Root, journal);
        _plans.Add(rec);
        meter?.Step("Putting back an interrupted organize", rec.Moves);
        DiscSetOrganizer.Execute(fs, rec, _undo, progress, token, meter);
        _report.Steps.Add($"PUT BACK: {rec.Moves} item(s) an interrupted organize had moved");
    }

    void WriteJournal(string text)
    {
        string path = "/" + DiscSetOrganizer.Journal;
        try { fs.WriteReplace(path, Encoding.UTF8.GetBytes(text)); }
        catch
        {
            // nothing has moved yet, and half a journal must not stay for the next save to act on
            try { fs.Delete(path); fs.Delete(path + ".NEW"); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            throw;
        }
        _journalOurs = true;
    }

    void MoveFiles()
    {
        // a journal this session has not read is the only record of an earlier save's moves: never replace it
        if (DiscSetOrganizer.ReadJournal(fs.Root) != null)
            throw new IOException($"an earlier organize was not finished: reopen the card and save once to put it back");
        var todo = CardEditSession.MovePlans(fs.Root, load);
        if (todo.FirstOrDefault(p => !p.Ok) is MovePlan bad)
            throw new IOException($"move {bad.SetName}: {string.Join("; ", bad.Errors)}");
        // write the new .cue files and take the checksums before the journal
        foreach (var (path, data) in todo.SelectMany(p => p.PreWrites))
        {
            CheckCardAndCancel();
            string host = fs.Host("/" + path);
            UndoFile(host, null);
            fs.WriteReplace("/" + path, data);
        }
        var verify = todo.Where(p => p.VerifyMd5 && p.Steps.Count > 0).Select(p => Online.OnlineRename.Snapshot(fs.Root, p)).ToList();
        if (todo.Any(p => p.Steps.Count > 0))
        {
            CheckCardAndCancel();
            WriteJournal(DiscSetOrganizer.JournalText(todo));
        }
        meter?.Step("Moving files on the card", todo.Sum(p => p.Moves));
        foreach (var plan in todo)
        {
            _plans.Add(plan);
            DiscSetOrganizer.Execute(fs, plan, _undo, progress, token, meter);
            _report.Steps.Add(plan.SetFolder != "" ? $"ORGANIZED: {plan.SetName} in /{plan.SetFolder} ({plan.Moves} move(s))"
                                                  : $"MOVED: {plan.SetName} ({plan.Moves} move(s))");
        }
        foreach (var snap in verify)
        {
            token.ThrowIfCancellationRequested();
            Online.OnlineRename.Verify(fs.Root, snap);
        }
        if (verify.Count > 0) _report.Steps.Add($"VERIFIED: {verify.Sum(v => v.Count)} moved file(s)");
        foreach (var plan in todo.Where(p => p.Steps.Count > 0 && p.SetFolder != "")) CoverForSetFolder(plan);
    }

    /// <summary>Gives a set's new folder its first disc's cover, as the menu shows the folder.</summary>
    void CoverForSetFolder(MovePlan plan)
    {
        var set = load.DiscSets.FirstOrDefault(s => s.Organize && !s.Split && s.Name == plan.SetName);
        if (set == null || set.Cover != null) return;
        string dir = fs.Host("/" + plan.SetFolder);
        if (HasFolderArt(dir)) return;
        var lead = set.Members.Where(m => m.Disc >= 1).OrderBy(m => m.Disc).ThenBy(m => m.Alt).FirstOrDefault();
        if (lead == null) return;
        string img = Map(lead.Path);
        string box = fs.Host("/" + (img.LastIndexOf('/') is int i and >= 0 ? img[..i] + "/" : "") + "BOX.TGA");
        string dest = Path.Combine(dir, "FOLDER.TGA");
        if (!File.Exists(box) || File.Exists(dest)) return;
        fs.Verify();
        UndoFile(dest, null);
        File.WriteAllBytes(dest, File.ReadAllBytes(box));
        _report.Steps.Add($"FOLDER ART: /{plan.SetFolder} (its first disc's cover)");
    }

    void CopyAddedGames()
    {
        if (load.PendingAdds.Count == 0) return;
        meter?.Step("Copying disc images onto the card", load.PendingAdds.Count);
        foreach (var add in load.PendingAdds)
        {
            CheckCardAndCancel();
            if (!fs.Absent("/" + add.To)) throw new IOException($"/{add.To} already exists on the card: nothing is copied onto it");
            MakeFolder(add.To);
            foreach (var f in OnlineBuckets.AddFiles(add.Source))
            {
                CheckCardAndCancel();
                string dest = Path.Combine(fs.Host("/" + add.To), Path.GetFileName(f));
                UndoFile(dest, null);
                CopyFile(f, dest, token);
            }
            Say($"ADDED: /{add.To}");
            meter?.Done(add.To);
        }
    }

    /// <summary>Copies a file, checks its size, and writes it through to the device before returning. Can be cancelled
    /// between blocks.</summary>
    static void CopyFile(string from, string to, CancellationToken token)
    {
        using (var src = new FileStream(from, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
        using (var dst = new FileStream(to, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20, FileOptions.WriteThrough))
        {
            var buf = new byte[1 << 20];
            int n;
            while ((n = src.Read(buf, 0, buf.Length)) > 0)
            {
                token.ThrowIfCancellationRequested();
                dst.Write(buf, 0, n);
            }
            dst.Flush(flushToDisk: true);
        }
        if (new FileInfo(to).Length != new FileInfo(from).Length) throw new IOException($"the copy of {from} is short");
    }

    void WriteOnlineDiscs()
    {
        if (load.PendingOnlineDiscs.Count == 0) return;
        meter?.Step("Writing Aether Online discs", load.PendingOnlineDiscs.Count);
        foreach (var d in load.PendingOnlineDiscs)
        {
            token.ThrowIfCancellationRequested();
            var written = new List<string>();
            void Unwrite()
            {
                Online.OnlinePatcher.Unwrite(written);
                written.Clear();                       // only once: the old disc may be back under the same name
            }
            _undo.Add(Unwrite);
            if (Online.OnlinePatcher.WriteDisc(fs, d, written, token, n => { _report.Steps.Add($"NOTE: {n}"); progress?.Invoke($"NOTE: {n}"); }) is string aside)
            {   // an update: the old disc comes back when the save is undone, and goes when it is done
                string old = fs.Host("/" + d.Replaces);
                _undo.Add(() => { Unwrite(); Online.OnlinePatcher.PutBack(aside, old); });
                _replacedAside.Add(aside);
            }
            Say($"ONLINE DISC: /{d.To}");
            meter?.Done(d.To);
        }
    }

    void RemoveJournalAndOldDiscs()
    {
        // a journal left behind would undo a finished save: when it cannot be deleted, undo the whole save
        if (_journalOurs || load.PendingRecovery != null) fs.Delete("/" + DiscSetOrganizer.Journal);
        foreach (var aside in _replacedAside)        // the save is done: updated discs' old versions go; what fails here, the next write clears
            try { Directory.Delete(aside, recursive: true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}
