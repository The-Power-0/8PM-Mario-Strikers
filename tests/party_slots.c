#include "../runtime/input/party_slots.h"
#include <assert.h>
int main(void) {
 PartySlots p={0}; uint32_t ids[]={8,3,1,5,9,2,7,4};
 for(int i=0;i<8;i++){assert(party_join(&p,ids[i])==i);assert(party_index(&p,ids[i])==i);assert(party_join(&p,ids[i])==-1);}
 assert(party_join(&p,10)==-1);assert(party_index(&p,10)==-1);
 party_leave(&p,3);assert(party_index(&p,3)==-1);assert(party_index(&p,1)==1);assert(party_join(&p,10)==7);
 return 0;
}
