"""Synthetic single FIFO model, integer microseconds, no device or media access."""
from collections import deque


def simulate(capacity, service, pause=0, size=24000, phase=0):
    queue=deque()
    consumed=[]
    resets=peak=0
    next_idr=0
    for t in range(0, 60_000_000, 1000):
        # 60 frames per second. One spontaneous IDR per second after any loss.
        incoming=t*60//1_000_000 != (t-1000)*60//1_000_000
        offset=(t//1_000_000*139000)%900000 if phase<0 else phase
        consuming=t%service==0 and not offset<=t%1_000_000<offset+pause
        if (incoming or consuming) and queue and t-queue[0]>=100000:
            queue.clear()
            resets+=1
            next_idr=((t+999999)//1_000_000)*1_000_000
        if incoming and t>=next_idr:
            if len(queue)>=capacity or (len(queue)+1)*size>8*1024*1024:
                queue.clear()
                resets+=1
                next_idr=(t//1_000_000+1)*1_000_000
            else:
                queue.append(t)
                peak=max(peak,len(queue))
        if consuming and queue:
            consumed.append(t-queue.popleft())
    return len(consumed),resets,peak,max(consumed,default=0)


if __name__=='__main__':
    for name,args in [('aligned',(10000,70000)),('shift',(10000,70000,24000,455000)),
                      ('jitter',(10000,70000,24000,-1)),('slow',(21000,)),
                      ('large',(10000,70000,3*1024*1024,-1))]:
        for n in (3,5,8):
            print(name,n,*simulate(n,*args))
