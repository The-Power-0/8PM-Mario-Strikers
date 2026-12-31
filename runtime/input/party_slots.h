/* Session-only, ordered controller roster. IDs are SDL instance IDs, not GUIDs. */
#ifndef PARTY_SLOTS_H
#define PARTY_SLOTS_H
#include <stdint.h>
typedef struct { uint32_t ids[8]; int count; } PartySlots;
static inline int party_index(const PartySlots *p, uint32_t id) {
    if (!id) return -1;
    for (int i=0;i<p->count;i++) if (p->ids[i]==id) return i;
    return -1;
}
static inline int party_join(PartySlots *p, uint32_t id) {
    if (!id || p->count==8 || party_index(p,id)>=0) return -1;
    p->ids[p->count]=id; return p->count++;
}
static inline void party_leave(PartySlots *p,uint32_t id) {
    int i=party_index(p,id); if(i<0)return;
    for(;i+1<p->count;i++)p->ids[i]=p->ids[i+1];
    p->ids[--p->count]=0;
}
#endif
