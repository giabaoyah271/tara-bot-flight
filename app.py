import hashlib
import hmac
import os
import threading
import time
from datetime import timedelta
import pandas as pd
import streamlit as st
from webflight.api import Serp, ServiceError, flight_params, flights, products, today, flight_link
from webflight.store import Store
from webflight.monitor import run_one
from webflight.public import make_snapshot, MemoryBoard, SessionSearchCache

st.set_page_config(page_title="Tara Flight | Public", page_icon="✈️", layout="wide")
def secret(name):
    try:
        return str(st.secrets.get(name, os.getenv(name, "")))
    except FileNotFoundError:
        return os.getenv(name, "")

@st.cache_resource
def limiter():
    return {"lock": threading.Lock(), "attempts": []}

def expected_hash():
    v = secret("OWNER_PASSWORD_SHA256").lower()
    return v if len(v)==64 and all(c in "0123456789abcdef" for c in v) else ""

def is_admin():
    expected = expected_hash()
    actual = st.session_state.get("auth_hash", "")
    return bool(expected and isinstance(actual,str) and hmac.compare_digest(actual,expected)
                and time.time()-st.session_state.get("last_seen",0)<1800)

def require_admin():
    if not is_admin():
        raise ServiceError("Chỉ quản trị viên được thực hiện thao tác này.")

def login_panel():
    if st.session_state.get("auth_hash") and not is_admin():
        st.session_state.clear()
    if is_admin():
        st.session_state.last_seen = time.time()
        st.sidebar.success("Quản trị viên")
        if st.sidebar.button("Đăng xuất"):
            st.session_state.clear()
            st.rerun()
        return True
    st.sidebar.caption("Khách · Chỉ xem")
    with st.sidebar.expander("Đăng nhập quản trị"):
        if not expected_hash():
            st.info("Chế độ quản trị chưa được cấu hình.")
        else:
            with st.form("login",clear_on_submit=True):
                pwd=st.text_input("Mã truy cập",type="password",max_chars=256)
                submit=st.form_submit_button("Đăng nhập",type="primary")
            if submit:
                state=limiter()
                with state["lock"]:
                    now=time.time()
                    state["attempts"]=[t for t in state["attempts"] if now-t<60]
                    allowed=len(state["attempts"])<5
                    if allowed: state["attempts"].append(now)
                if not allowed:
                    st.error("Quá nhiều lần thử. Thử lại sau 60 giây.")
                elif hmac.compare_digest(hashlib.sha256(pwd.encode()).hexdigest(),expected_hash()):
                    st.session_state.clear()
                    st.session_state.auth_hash=expected_hash()
                    st.session_state.last_seen=time.time()
                    st.rerun()
                else:
                    st.error("Mã truy cập không đúng.")
    return False

st.sidebar.title("TARA FLIGHT")
admin=login_panel()
pages=["Tổng quan","Tìm vé máy bay","So sánh sản phẩm"]
if admin: pages += ["Theo dõi giá","Cài đặt"]
page=st.sidebar.radio("Điều hướng",pages,key="nav_admin" if admin else "nav_public")
st.sidebar.caption("V2.1 · Public Release · Không dùng AI hoặc Telegram")
AIRPORTS = {"VCL":"Chu Lai","SGN":"TP.HCM","HAN":"Hà Nội","VII":"Vinh","DAD":"Đà Nẵng","PQC":"Phú Quốc",
            "HPH":"Hải Phòng","VDO":"Vân Đồn","DIN":"Điện Biên","THD":"Thanh Hóa","VDH":"Đồng Hới",
            "HUI":"Huế","UIH":"Quy Nhơn","TBB":"Tuy Hòa","CXR":"Cam Ranh","DLI":"Đà Lạt",
            "BMV":"Buôn Ma Thuột","PXU":"Pleiku","VCA":"Cần Thơ","VCS":"Côn Đảo","CAH":"Cà Mau","VKG":"Rạch Giá"}
def airport(label, default, key):
    opt = list(AIRPORTS) + ["Khác"]
    x = st.selectbox(label,opt,index=opt.index(default),format_func=lambda c:f"{AIRPORTS[c]} ({c})" if c in AIRPORTS else "Mã IATA khác (quốc tế)",key=key)
    return st.text_input("Mã IATA",max_chars=3,key=key+"_custom").upper() if x=="Khác" else x

def inputs(prefix):
    c1,c2 = st.columns(2)
    with c1:
        dep = airport("Sân bay đi","VCL",prefix+"dep")
    with c2:
        arr = airport("Sân bay đến","SGN",prefix+"arr")
    trip = st.radio("Loại vé",["Một chiều","Khứ hồi"],horizontal=True,key=prefix+"trip")
    c1,c2,c3=st.columns(3)
    out = c1.date_input("Ngày đi",today()+timedelta(days=1),min_value=today(),key=prefix+"out")
    ret = c2.date_input("Ngày về",out+timedelta(days=3),min_value=out,key=prefix+"ret") if trip=="Khứ hồi" else None
    adults = c3.number_input("Người lớn",1,9,1,key=prefix+"adults")
    return dep,arr,out,ret,adults

def client():
    require_admin()
    return Serp(secret("SERPAPI_KEY"))

def store():
    require_admin()
    return Store(secret("SUPABASE_URL"),secret("SUPABASE_KEY"))

def owner_search(params):
    require_admin()
    if "search_cache" not in st.session_state:
        st.session_state.search_cache=SessionSearchCache()
    return st.session_state.search_cache.search(params,lambda p: client().search(p))

@st.cache_resource
def memory_board():
    return MemoryBoard()

def public_db():
    url,key=secret("SUPABASE_URL"),secret("SUPABASE_KEY")
    return Store(url,key) if url and key else None

@st.cache_data(ttl=60,show_spinner=False,max_entries=8)
def read_persisted(kind):
    db=public_db()
    return db.public_snapshot(kind) if db else None

def read_public(kind):
    if secret("SUPABASE_URL") and secret("SUPABASE_KEY"):
        return read_persisted(kind)
    return memory_board().get(kind)

def publish(kind,title,rows,scope):
    require_admin()
    snapshot=make_snapshot(kind,title,rows,scope)
    db=public_db()
    if db:
        db.publish_snapshot(kind,snapshot)
        read_persisted.clear()
    else:
        memory_board().put(kind,snapshot)

def unpublish(kind):
    require_admin()
    db=public_db()
    if db:
        db.remove_snapshot(kind)
        read_persisted.clear()
    else:
        memory_board().remove(kind)

def publish_controls(kind,title,rows,scope,prefix):
    require_admin()
    with st.expander("Công bố kết quả cho khách"):
        st.caption("Chỉ công bố nếu bạn muốn mọi người xem tuyến, ngày hoặc tên sản phẩm này. Không công bố lịch sử cá nhân.")
        if not (secret("SUPABASE_URL") and secret("SUPABASE_KEY")):
            st.caption("Chưa có Supabase: bản công bố chỉ tồn tại đến khi máy chủ khởi động lại.")
        confirmed=st.checkbox("Tôi đồng ý công bố kết quả này",key=prefix+"_consent")
        if st.button("Công bố kết quả",key=prefix+"_publish",disabled=not confirmed):
            if confirmed:
                publish(kind,title,rows,scope)
                st.success("Đã công bố. Khách không thể truy vấn mới.")
        if st.button("Gỡ bản công bố",key=prefix+"_remove"):
            unpublish(kind)
            st.success("Đã gỡ bản công bố.")

def money(x):
    return f"{x:,.0f} ₫" if x is not None else "—"

def show_flights(rows, label, prefix):
    st.caption(label)
    if not rows:
        st.info("Không có kết quả chuyến bay.")
        return
    airlines=sorted(set(r["airline"] for r in rows))
    a,b,c=st.columns(3)
    selected=a.multiselect("Hãng hàng không",airlines,key=prefix+"air")
    direct=b.checkbox("Chỉ bay thẳng",key=prefix+"direct")
    order=c.selectbox("Sắp xếp",["Giá tăng dần","Thời gian bay ngắn nhất","Giờ khởi hành"],key=prefix+"order")
    cap=st.number_input("Giá tối đa (VND, 0 = không giới hạn)",min_value=0,step=100000,key=prefix+"cap")
    hours=st.slider("Khung giờ khởi hành",0,24,(0,24),key=prefix+"hours")
    def eligible(r):
        try:
            h=int(r["departure"].split()[-1].split(":")[0])
        except (ValueError,IndexError):
            h=None
        return (not selected or r["airline"] in selected) and (not direct or r["stops"]==0) and (not cap or (r["price"] is not None and r["price"]<=cap)) and (hours==(0,24) or (h is not None and hours[0]<=h<hours[1]))
    filtered=[r for r in rows if eligible(r)]
    k={"Giá tăng dần":"price","Thời gian bay ngắn nhất":"duration","Giờ khởi hành":"departure"}[order]
    filtered.sort(key=lambda r:(r[k] is None,r[k] if r[k] is not None else 0))
    prices=[r["price"] for r in filtered if r["price"] is not None]
    x,y,z=st.columns(3)
    x.metric("Giá thấp nhất",money(min(prices)) if prices else "—")
    y.metric("Kết quả",len(filtered))
    z.metric("Hãng / nhóm hãng",len(set(r["airline"] for r in filtered)))
    if filtered:
        frame=pd.DataFrame(filtered).drop(columns=["token"],errors="ignore").rename(columns={"airline":"Hãng","flight":"Chuyến","departure":"Khởi hành","arrival":"Đến","stops":"Điểm dừng","duration":"Phút bay","price":"Giá (VND)"})
        st.dataframe(frame,hide_index=True,use_container_width=True)
        for r in filtered[:5]:
            with st.container(border=True):
                a,b=st.columns([3,1])
                a.markdown(f"**{r['airline']}** · {r['flight']}")
                a.write(f"{r['departure']} → {r['arrival']} · {r['stops']} điểm dừng")
                b.metric("Giá tham khảo",money(r["price"]))
    else:
        st.info("Không có kết quả phù hợp bộ lọc.")

def show_products(rows,prefix):
    cap=st.number_input("Giá tối đa theo số tiền nguồn (0 = tất cả)",min_value=0,step=100000,key=prefix+"_cap")
    seller=st.multiselect("Nhà bán",sorted(set(r["seller"] for r in rows)),key=prefix+"_seller")
    filtered=[r for r in rows if (not seller or r["seller"] in seller) and (not cap or r["price"] is not None and r["price"]<=cap)]
    if filtered:
        st.dataframe(pd.DataFrame(filtered),hide_index=True,use_container_width=True,column_config={"link":st.column_config.LinkColumn("Nơi bán")})
    else:
        st.info("Không có kết quả.")

def guest_page(page):
    st.title("Tara Flight — "+page)
    st.caption("Chế độ xem công khai · Không cần đăng nhập · Không gọi SerpAPI")
    if page=="Tổng quan":
        st.write("Xem các bản kết quả được quản trị viên chủ động công bố. Giá có thể thay đổi.")
        a,b=st.columns(2)
        a.metric("Tìm kiếm mới","Chỉ quản trị")
        b.metric("Khách","Chỉ xem")
        st.info("Chọn Tìm vé máy bay hoặc So sánh sản phẩm ở menu.")
        return
    kind="flights" if page=="Tìm vé máy bay" else "products"
    try:
        snap=read_public(kind)
    except ServiceError:
        st.info("Dữ liệu công bố tạm thời không khả dụng.")
        return
    if not snap:
        st.info("Chưa có kết quả được công bố. Khách không thể thực hiện tìm kiếm mới.")
        return
    st.subheader(snap["title"])
    st.caption("Bản chụp công bố: "+snap["published_at"]+" · Không phải giá trực tiếp.")
    if kind=="flights":
        show_flights(snap["rows"],snap["scope"],"public_flight")
    else:
        show_products(snap["rows"],"public_shopping")

if not admin:
    guest_page(page)
    st.stop()

require_admin()
try:
    if page=="Tổng quan":
        st.title("Tara Flight — Bảng điều khiển")
        st.write("Tìm vé và so sánh giá bằng dữ liệu SerpAPI. Không cần chatbot.")
        a,b,c=st.columns(3)
        a.metric("Tìm vé","Một / khứ hồi")
        b.metric("Theo dõi","Tối đa 4/ngày")
        c.metric("Truy cập","Quản trị viên")
        st.info("Dùng menu bên trái. Giá tham khảo, không đặt vé trực tiếp.")
    elif page=="Tìm vé máy bay":
        st.title("Tìm vé máy bay")
        args=inputs("search")
        if st.button("Tìm chuyến bay",type="primary"):
            st.session_state.pop("flight_result",None)
            st.session_state.pop("return_result",None)
            p=flight_params(*args)
            with st.spinner("Đang truy vấn SerpAPI..."):
                st.session_state.flight_result=(p,flights(owner_search(p)))
        if "flight_result" in st.session_state:
            p,rows=st.session_state.flight_result
            st.subheader(f"{p['departure_id']} → {p['arrival_id']} · {p['outbound_date']}")
            st.link_button("Mở Google Flights",flight_link(p))
            show_flights(rows,"Giá khứ hồi dự kiến cho lựa chọn chiều đi; cần chọn chiều về để xác nhận." if p["type"]==1 else "Giá vé một chiều theo API.","out")
            publish_controls("flights",f"{p['departure_id']} → {p['arrival_id']} · {p['outbound_date']}",rows,
                             "Giá khứ hồi dự kiến; chưa chọn chiều về." if p["type"]==1 else "Giá một chiều tại thời điểm tìm kiếm.","out_public")
            if p["type"]==1:
                choices=[r for r in rows if r["token"]]
                if choices:
                    i=st.selectbox("Chọn chuyến đi để xem chiều về",range(len(choices)),format_func=lambda i:f"{choices[i]['flight']} | {choices[i]['departure']} | {money(choices[i]['price'])}")
                    if st.button("Tìm chuyến về (thêm 1 lượt API)"):
                        st.session_state.pop("return_result",None)
                        st.session_state.return_result=(choices[i]["flight"],flights(owner_search({**p,"departure_token":choices[i]["token"]})))
                    if "return_result" in st.session_state:
                        label,returned=st.session_state.return_result
                        show_flights(returned,f"Chiều về cho {label} · Giá hành trình khứ hồi do API trả về, không cộng hai giá.","back")
                else:
                    st.info("API không cung cấp mã chọn chiều đi.")
    elif page=="Theo dõi giá":
        st.title("Theo dõi giá")
        db=store()
        ws=db.watches()
        with st.expander("Thêm tuyến theo dõi",expanded=not ws):
            args=inputs("watch")
            target=st.number_input("Giá mục tiêu (VND)",min_value=1000,value=1500000,step=100000)
            if st.button("Lưu tuyến"):
                if len(ws)>=100 or sum(w["enabled"] and w["params"]["outbound_date"]>=today().isoformat() for w in ws)>=4:
                    st.warning("Giới hạn 100 tuyến đã lưu, 4 tuyến còn hiệu lực đang bật.")
                else:
                    db.add_watch(flight_params(*args),target)
                    st.rerun()
        if not ws:
            st.info("Chưa có tuyến theo dõi.")
        for w in ws:
            p=w["params"]; ident=w["id"]
            with st.expander(f"{p['departure_id']} → {p['arrival_id']} · {p['outbound_date']}"+(" · Đang bật" if w["enabled"] else " · Tạm dừng")):
                st.caption(f"Ngày về: {p.get('return_date','Một chiều')} | Mục tiêu: {money(w['target'])}")
                a,b=st.columns(2)
                if a.button("Tạm dừng" if w["enabled"] else "Bật lại",key="toggle"+ident):
                    if not w["enabled"] and sum(x["enabled"] and x["params"]["outbound_date"]>=today().isoformat() for x in ws)>=4:
                        st.warning("Đã đủ 4 tuyến đang bật.")
                    else:
                        db.enable(ident,not w["enabled"]); st.rerun()
                if b.button("Kiểm tra giá ngay",key="check"+ident):
                    try:
                        run_one(db,client(),w); st.rerun()
                    except ServiceError as e:
                        st.error(str(e))
                hist=db.history(ident)
                if hist:
                    df=pd.DataFrame(hist)
                    df["observed_at"]=pd.to_datetime(df["observed_at"],utc=True,format="mixed").dt.tz_convert("Asia/Ho_Chi_Minh")
                    valid=df[df["price"].notna()].sort_values("observed_at")
                    if not valid.empty:
                        latest=valid.iloc[-1]["price"]
                        c1,c2,c3=st.columns(3)
                        c1.metric("Giá gần nhất",money(latest))
                        c2.metric("Thấp nhất",money(valid["price"].min()))
                        c3.metric("Cao nhất",money(valid["price"].max()))
                        if latest<=w["target"] and hist[0]["status"]=="ok":
                            st.success("Giá lần kiểm tra gần nhất đã đạt mục tiêu.")
                        st.line_chart(valid.set_index("observed_at")["price"])
                    st.dataframe(df,hide_index=True,use_container_width=True)
                    st.download_button("Tải CSV",df.to_csv(index=False).encode("utf-8-sig"),file_name="tara-price-history.csv",key="csv"+ident)
                else:
                    st.caption("Chưa có lịch sử. Kiểm tra ngay hoặc bật workflow.")
    elif page=="So sánh sản phẩm":
        st.title("So sánh giá sản phẩm")
        with st.form("shopping"):
            q=st.text_input("Tên sản phẩm",max_chars=150)
            submit=st.form_submit_button("Tìm giá",type="primary")
        if submit and q.strip():
            st.session_state.pop("shopping",None)
            st.session_state.shopping=(q,products(owner_search({"engine":"google_shopping","q":q.strip(),"hl":"vi","gl":"vn"})))
        if "shopping" in st.session_state:
            q,rows=st.session_state.shopping
            st.caption(f"Kết quả: {q} · Giá và đơn vị tiền theo nguồn; kiểm tra trước khi mua.")
            show_products(rows,"owner_shopping")
            publish_controls("products",q,rows,"Giá tại thời điểm tìm kiếm.","shop_public")
    else:
        st.title("Cài đặt hệ thống")
        st.write("SerpAPI: "+("Đã cấu hình" if secret("SERPAPI_KEY") else "Chưa cấu hình"))
        st.write("Supabase: "+("Đã cấu hình" if secret("SUPABASE_URL") and secret("SUPABASE_KEY") else "Chưa cấu hình (tìm vé vẫn dùng được)"))
        if st.button("Kiểm tra hạn mức SerpAPI"):
            st.json(client().account())
        if st.button("Kiểm tra Supabase"):
            st.success(f"Kết nối OK · {len(store().watches())} tuyến.")
        st.caption("Không bật gói trả phí. Web không tự gọi API khi thay bộ lọc. Không hiển thị key hoặc log URL.")
        st.subheader("Quản lý dữ liệu công bố")
        if st.button("Gỡ toàn bộ bản công bố"):
            for kind in ("flights","products"): unpublish(kind)
            st.success("Đã gỡ dữ liệu công bố.")
except ServiceError as exc:
    st.error(str(exc))
