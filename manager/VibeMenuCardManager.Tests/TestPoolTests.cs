// Aether Card Manager, GPL-3.0-or-later.
// The test process's thread pool: xunit runs test bodies on it, and many of them block there (a child process, a flush
// to disk). A timer or a continuation of another test must not wait behind them: three download tests failed on their
// 2 s limit on silence in one day because their server and their client waited seconds for a pool thread.
using System.Diagnostics;

namespace VibeMenuCardManager.Tests;

public class TestPoolTests
{
    [Fact]
    public void With_sixteen_pool_threads_blocked_a_new_work_item_still_gets_a_thread_at_once()
    {
        int[] state = new int[3];       // blocking items started, the probe ran, the blocking items may go
        try
        {
            for (int i = 0; i < 16; i++)
                ThreadPool.UnsafeQueueUserWorkItem(_ => { Interlocked.Increment(ref state[0]); while (Volatile.Read(ref state[2]) == 0) Thread.Sleep(5); }, null);
            ThreadPool.UnsafeQueueUserWorkItem(_ => Volatile.Write(ref state[1], 1), null);
            var clock = Stopwatch.StartNew();
            // measured on 4 CPUs: with the minimum set 35 ms, 1.5 s when every CPU is taken twice; without it 10 s at the least
            while (clock.ElapsedMilliseconds < 4000 && (Volatile.Read(ref state[1]) == 0 || Volatile.Read(ref state[0]) < 16)) Thread.Sleep(5);
            Assert.True(Volatile.Read(ref state[1]) == 1, $"a work item queued behind blocked pool threads had no thread after {clock.ElapsedMilliseconds} ms; {Volatile.Read(ref state[0])} of the 16 blocking ones had started");
            Assert.Equal(16, Volatile.Read(ref state[0]));
        }
        finally { Volatile.Write(ref state[2], 1); }
    }

    [Fact]
    public void The_pool_may_start_sixty_four_threads_without_waiting()
    {
        ThreadPool.GetMinThreads(out int workers, out _);
        Assert.True(workers >= 64, $"the pool's minimum is {workers}");
    }
}
