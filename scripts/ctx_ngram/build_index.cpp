// 语料计数索引（`clustering/ctx_ngram.py` 读）：全库里每个形近字位置，按左右 1–2 字的上下文数组内各字的次数。
// 用法: build_index docs.tsv fold.tsv groups.txt 最少次数 输出目录（前三个由 book-text scripts/layered_lm/corpus.py 与 groups.txt 给）
// docs.tsv 里自整理的书（第 4 列为 1）连同同名、书名含它的文本（注本、选本）全部剔除，模型才不会拿一部书自己给自己作证。
// 键 = 字组(8 位) | 上下文种类(3 位) | 甲字(18 位) | 乙字(18 位)；种类 0 无上下文 1 左1 2 右1 3 左1右1 4 左2左1 5 右1右2
#include <bits/stdc++.h>
#include <filesystem>
#include <thread>
#include <atomic>
using namespace std; namespace fs=std::filesystem;
typedef uint64_t u64; typedef uint32_t u32; const int NB=64,NT=4;
vector<u32> fold_(0x30000); unordered_map<u32,pair<int,int>> grp;
static bool han(u32 c){return (c>=0x3400&&c<0xa000)||(c>=0xf900&&c<0xfb00)||(c>=0x20000&&c<0x30000)||c==0x25a1;}
string slurp(const string&p){ifstream f(p,ios::binary);return string(istreambuf_iterator<char>(f),{});}
void parse(const string&s,vector<u32>&t){
  size_t i=0,n=s.size(); bool ls=true,hd=false;
  while(i<n){unsigned char c=s[i];u32 cp;int l;
    if(c<0x80){cp=c;l=1;}else if(c<0xe0){cp=c&31;l=2;}else if(c<0xf0){cp=c&15;l=3;}else{cp=c&7;l=4;}
    for(int k=1;k<l&&i+k<n;k++)cp=cp<<6|(s[i+k]&63); i+=l;
    if(cp=='\n'){ls=true;hd=false;continue;}
    if(ls&&cp=='#')hd=true; ls=false; if(!hd&&han(cp))t.push_back(cp);}
}
vector<string> split(const string&l){vector<string>c;string x;stringstream ss(l);while(getline(ss,x,'\t'))c.push_back(x);return c;}
int main(int ac,char**av){
  if(ac<6){fprintf(stderr,"参数不足\n");return 1;}
  for(u32 i=0;i<fold_.size();i++)fold_[i]=i; {ifstream f(av[2]);u32 a,b;while(f>>a>>b)if(a<fold_.size())fold_[a]=b;}
  {ifstream f(av[3]);string l;int g=0;while(getline(f,l)){vector<u32>t;parse(l,t);if(t.size()<2)continue;for(size_t i=0;i<t.size();i++)grp[t[i]]={g,(int)i};g++;}}
  u32 mn=atoi(av[4]);
  struct Doc{string dir,title;bool own;size_t sz=0;}; vector<Doc>D; set<string>own;
  {ifstream f(av[1]);string l;while(getline(f,l)){auto c=split(l);D.push_back({c[0],c[1],c[3]=="1"});if(c[3]=="1")own.insert(c[1]);}}
  // 同一作品: 书名相同，或书名含登记作品名(注本、选本)；汉书/后汉书不互相算
  auto same=[&](const string&t){for(auto&o:own){if(t==o)return true;if(o.size()>=6&&t.find(o)!=string::npos&&!(o=="汉书"&&t.find("后汉书")!=string::npos))return true;}return false;};
  vector<Doc>U; int drop=0; for(auto&d:D){if(same(d.title)){drop++;continue;}for(auto&e:fs::directory_iterator(d.dir))if(e.path().extension()==".md")d.sz+=e.file_size();U.push_back(d);}
  sort(U.begin(),U.end(),[](auto&a,auto&b){return a.sz>b.sz;});
  vector<vector<vector<u64>>>B(NT,vector<vector<u64>>(NB)); atomic<size_t>nx{0},chars{0},sites{0};
  auto work=[&](int w){size_t q;while((q=nx++)<U.size()){for(auto&e:fs::directory_iterator(U[q].dir)){if(e.path().extension()!=".md")continue;
    vector<u32>t;parse(slurp(e.path()),t);long n=t.size();chars+=n;auto F=[&](long i)->u64{return i<0||i>=n?1:t[i]<0x30000?fold_[t[i]]:t[i];};
    for(long i=0;i<n;i++){auto it=grp.find(t[i]);if(it==grp.end())continue;sites++;u64 g=it->second.first,l=it->second.second,a=F(i-1),a2=F(i-2),b=F(i+1),b2=F(i+2);
      u64 z[6][3]={{0,0,0},{1,a,0},{2,b,0},{3,a,b},{4,a2,a},{5,b,b2}};
      for(auto&x:z){u64 k=(((g<<3|x[0])<<18|x[1])<<18|x[2]);B[w][(k*0x9e3779b97f4a7c15ULL)>>58].push_back(k<<2|l);}}}}};
  {vector<thread>th;for(int i=0;i<NT;i++)th.emplace_back(work,i);for(auto&t:th)t.join();}
  struct R{u64 k;u32 c[4];}; vector<vector<R>>O(NB); atomic<int>nb{0}; atomic<size_t>uq{0};
  auto red=[&]{int b;while((b=nb++)<NB){vector<u64>v;for(auto&x:B){v.insert(v.end(),x[b].begin(),x[b].end());vector<u64>().swap(x[b]);}sort(v.begin(),v.end());
    for(size_t i=0;i<v.size();){R r{v[i]>>2,{}};u32 s=0;while(i<v.size()&&v[i]>>2==r.k){r.c[v[i]&3]++;s++;i++;}uq++;if(s>=mn)O[b].push_back(r);}}};
  {vector<thread>th;for(int i=0;i<NT;i++)th.emplace_back(red);for(auto&t:th)t.join();}
  vector<R>A;for(auto&o:O){A.insert(A.end(),o.begin(),o.end());vector<R>().swap(o);}sort(A.begin(),A.end(),[](const R&a,const R&b){return a.k<b.k;});
  FILE*fk=fopen((string(av[5])+"/keys.bin").c_str(),"wb"),*fc=fopen((string(av[5])+"/counts.bin").c_str(),"wb");
  for(auto&r:A){fwrite(&r.k,8,1,fk);fwrite(r.c,4,4,fc);}fclose(fk);fclose(fc);
  printf("文本 %zu 份(剔除同作品 %d) 字 %zu 形近字位置 %zu 键 %zu 留下 %zu\n",U.size(),drop,chars.load(),sites.load(),uq.load(),A.size());
}
