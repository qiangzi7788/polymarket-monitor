import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone
import time

# 设置页面配置
st.set_page_config(
    page_title="Polymarket 监控看板",
    page_icon="🔮",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 自定义 CSS 美化
st.markdown("""
<style>
    .stProgress > div > div > div > div {
        background-color: #00C0F2;
    }
    .big-font {
        font-size:20px !important;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

class PolymarketService:
    def __init__(self):
        self.base_url = "https://gamma-api.polymarket.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        }

    def parse_json_field(self, field):
        import json
        if isinstance(field, str):
            try:
                return json.loads(field)
            except:
                return []
        return field if isinstance(field, list) else []

    def get_top_markets(self, limit=20):
        try:
            params = {
                "limit": limit,
                "active": "true",
                "closed": "false",
                "order": "volume",
                "ascending": "false"
            }
            url = f"{self.base_url}/events"
            response = requests.get(url, headers=self.headers, params=params)
            if response.status_code == 200:
                data = response.json()
                # 兼容直接返回 list 或 dict 的情况
                return data if isinstance(data, list) else data.get('data', [])
        except Exception as e:
            st.error(f"API 请求失败: {e}")
        return []

    def scan_opportunities(self, limit=50, min_vol=10000, prob_min=0.96, prob_max=0.99, hours_left=24):
        try:
            events = self.get_top_markets(limit=limit)
        except:
            return []

        now = datetime.now(timezone.utc)
        opportunities = []

        for event in events:
            markets = event.get('markets', [])
            for m in markets:
                # 过滤 Vol
                try:
                    vol = float(m.get('volume', 0))
                except:
                    vol = 0
                if vol < min_vol:
                    continue

                # 过滤时间
                end_date_str = m.get('endDate') or event.get('endDate')
                if not end_date_str:
                    continue
                try:
                    end_date = datetime.fromisoformat(end_date_str.replace('Z', '+00:00'))
                except:
                    continue
                
                time_diff = end_date - now
                if not (timedelta(hours=0) < time_diff <= timedelta(hours=hours_left)):
                    continue

                # 过滤概率
                outcomes = self.parse_json_field(m.get('outcomes', []))
                outcome_prices = self.parse_json_field(m.get('outcomePrices', []))
                
                if not (outcomes and outcome_prices and len(outcomes) == len(outcome_prices)):
                    continue

                max_prob = 0.0
                target_outcome = ""
                prices_display = []
                
                for o, p in zip(outcomes, outcome_prices):
                    try:
                        pv = float(p)
                        prices_display.append(f"{o}: {pv:.2f}")
                        if pv > max_prob:
                            max_prob = pv
                            target_outcome = o
                    except:
                        pass
                
                if prob_min <= max_prob <= prob_max:
                    # 获取链接
                    slug = event.get('slug') or m.get('slug')
                    url = f"https://polymarket.com/event/{slug}" if slug else ""
                    
                    opportunities.append({
                        "Question": m.get('question'),
                        "Event": event.get('title'),
                        "Max Prob": max_prob,
                        "Outcome": target_outcome,
                        "Time Left": str(time_diff).split('.')[0],
                        "Volume": vol,
                        "Prices": ", ".join(prices_display),
                        "Link": url
                    })
        
        # 按概率从高到低排序
        opportunities.sort(key=lambda x: x['Max Prob'], reverse=True)
        return opportunities

# --- Streamlit UI ---

st.title("🔮 Polymarket 智能监控台")

# 侧边栏配置
with st.sidebar:
    st.header("⚙️ 监控配置")
    
    st.subheader("捡漏扫描设置")
    min_vol = st.number_input("最小交易量 ($)", value=10000, step=1000)
    hours = st.slider("剩余时间 (小时)", 1, 72, 24)
    prob_range = st.slider("概率区间", 0.90, 0.99, (0.96, 0.99))
    scan_limit = st.slider("扫描市场数量 (Top N)", 20, 100, 50)
    
    st.markdown("---")
    st.info("数据来源: Polymarket Gamma API")

# 主页 Tab
tab1, tab2 = st.tabs(["🎯 捡漏扫描器 (Arbitrage)", "🔥 热门市场 (Hot)"])

service = PolymarketService()

with tab1:
    st.markdown("### 高确定性机会扫描")
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("🚀 开始扫描", type="primary", use_container_width=True):
            with st.spinner('正在扫描链上数据...'):
                opps = service.scan_opportunities(
                    limit=scan_limit,
                    min_vol=min_vol,
                    prob_min=prob_range[0],
                    prob_max=prob_range[1],
                    hours_left=hours
                )
                st.session_state['opps'] = opps
                st.session_state['last_scan'] = datetime.now().strftime("%H:%M:%S")

    with col2:
        if 'last_scan' in st.session_state:
            st.caption(f"上次更新: {st.session_state['last_scan']}")

    if 'opps' in st.session_state:
        data = st.session_state['opps']
        if data:
            st.success(f"🔍 发现 {len(data)} 个符合条件的机会！")
            
            # 使用 Dataframe 展示，配置链接列
            df = pd.DataFrame(data)
            
            st.dataframe(
                df,
                column_config={
                    "Link": st.column_config.LinkColumn(
                        "跳转链接", display_text="👉 前往 Polymarket"
                    ),
                    "Max Prob": st.column_config.ProgressColumn(
                        "获胜概率", format="%.2f", min_value=0, max_value=1
                    ),
                    "Volume": st.column_config.NumberColumn(
                        "总交易量 ($)", format="$%d"
                    )
                },
                use_container_width=True,
                hide_index=True
            )
        else:
            st.warning("暂无符合过滤条件的机会。")
    else:
        st.info("点击左侧按钮开始扫描。")

with tab2:
    st.markdown("### 🔥 实时热门市场")
    if st.button("🔄 刷新列表"):
        st.session_state.pop('hot_markets', None)
    
    markets = service.get_top_markets(limit=10)
    
    for m in markets:
        with st.container():
            c1, c2 = st.columns([3, 1])
            title = m.get('title')
            slug = m.get('slug')
            url = f"https://polymarket.com/event/{slug}"
            vol = float(m.get('volume', 0))
            
            with c1:
                st.markdown(f"#### [{title}]({url})")
                # 显示子市场预测
                sub_markets = m.get('markets', [])[:3]
                for sub in sub_markets:
                    q = sub.get('question')
                    outcomes = service.parse_json_field(sub.get('outcomes', []))
                    prices = service.parse_json_field(sub.get('outcomePrices', []))
                    
                    if outcomes and prices:
                        # 找到概率最大的项
                        best_o, best_p = "", 0.0
                        for o, p in zip(outcomes, prices):
                            try:
                                pv = float(p)
                                if pv > best_p:
                                    best_p = pv
                                    best_o = o
                            except: pass
                        
                        st.write(f"- {q}")
                        st.progress(best_p, text=f"{best_o}: {best_p:.2f}")
            
            with c2:
                st.metric("Total Vol", f"${vol:,.0f}")
            
            st.divider()

# Footer
st.markdown("---")
st.caption("Designed for Alpha Traders 🚀")
