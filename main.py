# main.py
import streamlit as st
import utils
from streamlit_option_menu import option_menu # 라이브러리 임포트
from views import dashboard, goal_setting, portfolio, data_mgmt, monthly_guide, backtest

def main():
    # 1. 페이지 설정
    st.set_page_config(
        page_title="은퇴 자산 관리 - Show Me The Money", 
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 2. 데이터 초기화
    utils.init_data()
    
    # 3. 사이드바 UI 구성
    
    with st.sidebar:
        st.markdown("""
            <style>
                @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css');

                .header-box {
                    background: linear-gradient(135deg, #ff4b4b 0%, #dc3545 100%);
                    padding: 25px 20px;
                    border-radius: 15px;
                    color: white;
                    margin-bottom: 25px;
                    box-shadow: 0 4px 15px rgba(255, 75, 75, 0.3);
                    font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, system-ui, Roboto, sans-serif;

                    /* 가운데 정렬을 위한 핵심 속성 */
                    text-align: center;
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    justify-content: center;
                }
                
                .header-subtitle {
                    font-size: 0.75rem;
                    font-weight: 300;
                    letter-spacing: 1px;
                    text-transform: uppercase;
                    opacity: 0.9;
                    margin-bottom: 5px;
                }
                
                .header-title {
                    font-size: 1.4rem;
                    font-weight: 800;
                    line-height: 1.2;
                }
            </style>
            <div class="header-box">
                <div class="header-subtitle">Retirement Management</div>
                <div class="header-title">SHOW ME THE<br/>MONEY</div>
            </div>
        """, unsafe_allow_html=True)
        st.divider()
        
        # 메뉴 아이템 정의 (이모지 제외, 깔끔한 텍스트로 변경)
        # 딕셔너리의 키를 메뉴 이름과 매칭시킵니다.
        pages = {
            "대시보드": {"func": dashboard.render_dashboard, "icon": "graph-up"},
            "목표 설정": {"func": goal_setting.render_goals, "icon": "bullseye"},
            "포트폴리오": {"func": portfolio.render_portfolio, "icon": "briefcase"},
            "월별 매수 가이드": {"func": monthly_guide.render_monthly_guide, "icon": "cart"},
            "백테스트": {"func": backtest.render_backtest, "icon": "speedometer2"},
            "데이터 관리": {"func": data_mgmt.render_data, "icon": "database"}
        }

        # streamlit-option-menu 위젯 생성
        selected_page = option_menu(
            menu_title=None,
            options=list(pages.keys()),
            icons=[v['icon'] for v in pages.values()],
            default_index=0,
            styles={
                "container": {
                    "padding": "0!important", 
                    "background-color": "transparent" # 컨테이너 배경 투명
                },
                "icon": {
                    "color": "var(--text-color)", # [변경] 테마에 따라 자동으로 색상 변경
                    "font-size": "18px"
                },
                "nav-link": {
                    "font-size": "16px", 
                    "text-align": "left", 
                    "margin": "0px", 
                    "background-color": "transparent", # 기본 링크 배경 투명
                    "--hover-color": "#ff4b4b"        # 마우스 오버 시 빨간색
                },
                "nav-link-selected": {
                    "background-color": "#ff4b4b"     # 선택 시 빨간색 유지
                },
            }
        )
        
        st.divider()
        # st.caption(f"Current Page: {selected_page}") # 필요 시 주석 해제

    # 4. 선택된 페이지 렌더링
    if selected_page in pages:
        pages[selected_page]["func"]()

if __name__ == "__main__":
    main()