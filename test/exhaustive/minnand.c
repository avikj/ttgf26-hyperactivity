#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
static int N, MASKBITS; static uint32_t full, target; static uint32_t sig[64]; static int ns;
static long nodes;
static int dfs(int left){
  for(int i=0;i<ns;i++) if(sig[i]==target) return 1;
  if(left==0) return 0;
  nodes++;
  /* last gate must eventually produce target; prune: require new gate uses most recent gate if ns>N (canonical order heuristic omitted for soundness) */
  for(int a=0;a<ns;a++) for(int b=a;b<ns;b++){
    uint32_t t=(~(sig[a]&sig[b]))&full;
    int dup=0; for(int k=0;k<ns;k++) if(sig[k]==t){dup=1;break;}
    if(dup) continue;
    if(left==1 && t!=target) continue;
    sig[ns++]=t;
    if(dfs(left-1)) {ns--; return 1;}
    ns--;
  }
  return 0;
}
int main(int argc,char**argv){
  N=atoi(argv[1]); target=strtoul(argv[2],0,16); int maxg=atoi(argv[3]);
  int R=1<<N; full=(R==32)?0xffffffffu:((1u<<R)-1);
  for(int i=0;i<N;i++){uint32_t t=0; for(int m=0;m<R;m++) if((m>>i)&1) t|=1u<<m; sig[i]=t;}
  for(int g=0; g<=maxg; g++){ ns=N; if(dfs(g)){printf("min=%d\n",g); return 0;} fprintf(stderr,"  no circuit with %d gates (nodes=%ld)\n",g,nodes); fflush(stderr);}
  printf("min>%d\n",maxg); return 0;
}
