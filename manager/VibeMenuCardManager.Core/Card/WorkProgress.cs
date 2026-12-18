// Aether Card Manager, GPL-3.0-or-later.
// Detailed progress for the long card operations (Save changes, Prepare / Update, the PC backup, the save import):
// the step's name, files done of the step's total, the current file, whether Cancel is still safe (before the write
// phase, or where the step undoes itself), and an ETA only when it is measurable -- a step with a known total that has
// run at least a second and finished two items; never a guess.
using System.Diagnostics;

namespace VibeMenuCardManager.Core.Card;

public sealed record WorkProgress(string Step, int Done, int Total, string Current, bool CanCancel, TimeSpan? Eta)
{
    /// <summary>"Copying Aether to the card · 3 of 12 · aether/ART.PAK · about 20 s left".</summary>
    public string Text
    {
        get
        {
            var parts = new List<string> { Step };
            if (Total > 0) parts.Add($"{Done} of {Total}");
            if (Current != "") parts.Add(Current);
            if (Eta is TimeSpan e) parts.Add(e.TotalSeconds < 60 ? $"about {Math.Max(1, (int)Math.Ceiling(e.TotalSeconds))} s left"
                                                                 : $"about {(int)Math.Ceiling(e.TotalMinutes)} min left");
            return string.Join(" · ", parts);
        }
    }
}

/// <summary>Turns step/item calls into WorkProgress reports (thread-safe enough for one worker thread).</summary>
public sealed class ProgressMeter(Action<WorkProgress>? sink)
{
    readonly Stopwatch _sw = new();
    string _step = "";
    int _done, _total;
    bool _cancel = true;

    public WorkProgress? Last { get; private set; }

    /// <summary>A new step: its name, how many items it has (0: not countable) and whether Cancel is safe in it.</summary>
    public void Step(string name, int total = 0, bool canCancel = true)
    {
        (_step, _total, _done, _cancel) = (name, total, 0, canCancel);
        _sw.Restart();
        Emit("");
    }

    /// <summary>The current item starts.</summary>
    public void Item(string current) => Emit(current);

    /// <summary>The current item is done.</summary>
    public void Done(string current = "")
    {
        _done++;
        Emit(current);
    }

    void Emit(string current)
    {
        TimeSpan? eta = null;
        if (_total > 0 && _done >= 2 && _done < _total && _sw.Elapsed.TotalSeconds >= 1)
            eta = TimeSpan.FromTicks(_sw.Elapsed.Ticks / _done * (_total - _done));
        Last = new WorkProgress(_step, Math.Min(_done, _total > 0 ? _total : _done), _total, current, _cancel, eta);
        sink?.Invoke(Last);
    }
}
