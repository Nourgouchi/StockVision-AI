"""Local preparation of workshop demand. Never persist customers or raw invoices."""
import hashlib,io,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd

ROOT = "https://media.githubusercontent.com/media/elusive666/Mahindra-First-Choice-Capstone-Project/master/Data/"
SOURCES = {
 "Final_invoice.csv": (160710112,"729804b8623cb6ed5586d25997b3fb042cd240bd2549b4b5898143acd4bdc5ef"),
 "JTD.csv": (423906095,"ce263fb331c44e3832bef77088e0d11f6bb7dbe690d056065fe790b192c4f4f6"),
}
folder=Path("data/local/mfcs")
folder.mkdir(exist_ok=True, parents=True)

def download(name):
    size,digest=SOURCES[name]
    step=8*1024**2
    def chunk(offset):
        end=min(offset+step,size)-1
        for attempt in range(5):
            try:
                r=httpx.get(ROOT+name,headers={"Range":f"bytes={offset}-{end}"},timeout=100,follow_redirects=True)
                if r.status_code==206 and len(r.content)==end-offset+1:
                    return r.content
            except httpx.HTTPError:
                pass
            time.sleep(2+attempt)
        raise RuntimeError((name,offset))
    data=io.BytesIO()
    with ThreadPoolExecutor(max_workers=5) as pool:
        for part in pool.map(chunk,range(0,size,step)):
            data.write(part)
            print(name,data.tell(),flush=True)
    assert hashlib.sha256(data.getbuffer()).hexdigest()==digest
    data.seek(0)
    return data

def extract():
    orders=pd.read_csv(download("Final_invoice.csv"),encoding="latin1",dtype=str,
        usecols=["Job Card No","Invoice Date","Plant","Plant Name1"]).dropna().drop_duplicates()
    orders=orders[~orders["Job Card No"].duplicated(keep=False)]
    print(orders["Invoice Date"].agg(["min","max"]),orders.Plant.value_counts().head(12),flush=True)
    counts=[]
    for df in pd.read_csv(download("JTD.csv"),encoding="latin1",chunksize=150000,dtype=str,
            usecols=["DBM Order","Material","Description","Item Category","Order Quantity","Target quantity UoM"]):
        df=df[(df["Target quantity UoM"]=="EA") & (df["Item Category"]=="P002")].dropna().copy()
        df["qty"]=pd.to_numeric(df["Order Quantity"],errors="coerce")
        df=df[(df.qty>0)&(df.qty%1==0)].merge(orders,left_on="DBM Order",right_on="Job Card No")
        df["Description"]=df.Description.str.upper().str.strip()
        counts.append(df.groupby(["Plant","Plant Name1","Invoice Date","Material","Description"]).qty.sum())
    out=pd.concat(counts).groupby(level=[0,1,2,3,4]).sum().reset_index()
    out.qty=out.qty.astype(int)
    print(len(out),out.qty.sum(),flush=True)
    out.to_csv(folder/"parts.csv.gz",index=False)



def select_parts():
    catalog = pd.read_csv("stockvision/catalogue_fr.csv", sep=";")
    assert catalog.reference.is_unique and catalog.name.is_unique
    df = pd.read_csv(folder/"parts.csv.gz", dtype={"Material": str}).rename(columns={
        "Invoice Date":"day","Material":"reference","Description":"original_label",
        "Plant":"plant","Plant Name1":"city"})
    df = df[df.plant.str.fullmatch("BC[0-9]{2}") & df.day.between("2015-11-01","2016-10-31")]
    df = df.merge(catalog[["reference"]],on="reference")
    before = df[df.day <= "2016-10-03"]
    counts = before.groupby(["reference","plant"]).day.nunique().reset_index()
    eligible = counts[counts.day >= 2].sort_values(["day","plant"],ascending=[False,True])
    chosen = eligible.groupby("reference").head(2)
    labels = before.groupby("reference").original_label.agg(lambda col:col.mode().iloc[0])
    out = df.merge(chosen[["reference","plant"]]).groupby(
        ["plant","city","reference","day"],as_index=False).qty.sum()
    out["original_label"] = out.reference.map(labels)
    out["city"] = out.city.str.replace("â\x80\x93","-",regex=False).str.title()
    assert set(out.reference)==set(catalog.reference)
    assert out.groupby("plant").city.nunique().max()==1
    out.to_csv(folder/"selection.csv",index=False)
    print(out.agg({"reference":"nunique","plant":"nunique","qty":"sum"}),out.groupby(["plant","reference"]).ngroups)
    print(out.groupby("plant").city.first().to_dict())

if __name__=="__main__":
    if not (folder/"parts.csv.gz").exists():
        extract()
    select_parts()
