"""Authenticated SmartSupport application entry point."""
from pathlib import Path
import time
import os
import streamlit as st
from contextlib import closing
from database import db, platform
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from database.platform import _connect
from dashboard.platform_ui import render_customer, render_agent, render_admin
from dashboard.lab_ui import render_lab
from dashboard.theme import inject_theme
from core.ai import ask as ask_gemini, settings as ai_settings

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv('SMARTSUPPORT_DB_PATH', str(ROOT / 'database' / 'smartsupport.db'))).expanduser()


def _setup():
    db.initialize_database(DB_PATH, seed_demo_data=True)
    platform.initialize(DB_PATH)


def _user_count():
    with closing(_connect(DB_PATH)) as con:
        return int(con.execute('SELECT COUNT(*) FROM app_users').fetchone()[0])


def _auth_screen():
    st.title('SmartSupport AI')
    st.caption('Secure customer support powered by a five-agent LangGraph workflow.')
    if _user_count() == 0:
        st.subheader('Create the first administrator')
        with st.form('first_admin'):
            name = st.text_input('Full name')
            email = st.text_input('Email')
            password = st.text_input('Password (minimum 10 characters)', type='password')
            confirm = st.text_input('Confirm password', type='password')
            submitted = st.form_submit_button('Create administrator', type='primary')
        if submitted:
            if password != confirm:
                st.error('Passwords do not match.')
            else:
                try:
                    platform.create_first_admin(DB_PATH, name, email, password)
                    st.success('Administrator created. Please sign in.')
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        return

    login_tab, register_tab = st.tabs(['Sign in', 'Create customer account'])
    with login_tab:
        with st.form('login'):
            email = st.text_input('Email address')
            password = st.text_input('Password', type='password')
            submitted = st.form_submit_button('Sign in', type='primary')
        if submitted:
            user = platform.authenticate(DB_PATH, email, password)
            if user:
                st.session_state['authenticated_user'] = user
                st.session_state['last_seen_at'] = time.time()
                st.rerun()
            st.error('Sign-in failed. Check your credentials or account status.')
    with register_tab:
        with st.form('register_customer'):
            name = st.text_input('Full name', key='reg_name')
            email = st.text_input('Email address', key='reg_email')
            password = st.text_input('Password (minimum 10 characters)', type='password', key='reg_pw')
            confirm = st.text_input('Confirm password', type='password', key='reg_confirm')
            submitted = st.form_submit_button('Register')
        if submitted:
            if password != confirm:
                st.error('Passwords do not match.')
            else:
                try:
                    platform.register_customer(DB_PATH, name, email, password)
                    st.success('Account created. Sign in to continue.')
                except Exception as exc:
                    st.error(str(exc))


def run_app():
    st.set_page_config(page_title='SmartSupport AI', page_icon='✦', layout='wide')
    _setup()
    user = st.session_state.get('authenticated_user')
    if user:
        user = platform.get_session_user(DB_PATH, user.get('user_id'))
        if user is None:
            st.session_state.pop('authenticated_user', None)
            st.session_state.pop('last_seen_at', None)
            st.session_state.pop('active_conversation', None)
            st.warning('Your account is inactive or no longer exists. Please sign in again.')
        else:
            st.session_state['authenticated_user'] = user
    if user:
        last_seen = st.session_state.get('last_seen_at', time.time())
        if time.time() - last_seen > 1800:
            st.session_state.pop('authenticated_user', None)
            st.session_state.pop('last_seen_at', None)
            st.warning('Your session expired after 30 minutes of inactivity. Please sign in again.')
            _auth_screen()
            return
        st.session_state['last_seen_at'] = time.time()
    if not user:
        _auth_screen()
        return
    inject_theme(user['role'], user['full_name'])
    with st.sidebar:
        st.markdown('### SmartSupport AI')
        st.write(user['full_name'])
        st.caption(f"{user['role']} · {user['email']}")
        if user['role'] == 'Admin':
            with st.expander('Gemini AI setup', expanded=False):
                st.caption('Optional response wording. The specialist workflow remains responsible for routing and verified facts.')
                st.session_state.setdefault('gemini_api_key', '')
                configured_ai = ai_settings()
                st.caption('AI status: ' + ('server key configured, customers get AI replies too' if configured_ai['key'] else 'no server key configured (customers get rule answers unless you add one)'))
                st.session_state.setdefault('gemini_model', configured_ai['model'])
                st.session_state.gemini_api_key = st.text_input(
                    'Gemini API key', value=st.session_state.gemini_api_key,
                    type='password', key='gemini_api_key_input'
                )
                st.session_state.gemini_model = st.text_input(
                    'Gemini model', value=st.session_state.gemini_model,
                    key='gemini_model_input'
                )
                if st.button('Test Gemini connection', key='test_gemini'):
                    try:
                        test_config = ai_settings(st.session_state.gemini_api_key, st.session_state.gemini_model)
                        if not test_config['key']:
                            raise ValueError('Enter your Gemini API key first.')
                        answer = ask_gemini(test_config, 'Reply with exactly OK.', 'Connection test')
                        if 'OK' not in answer.upper():
                            st.warning('The model responded, but not with the expected test text.')
                        else:
                            st.success('Gemini connection successful.')
                    except Exception as exc:
                        st.error(f'Gemini connection failed: {exc}')
        if st.button('Sign out', width="stretch"):
            st.session_state.pop('authenticated_user', None)
            st.session_state.pop('active_conversation', None)
            st.session_state.pop('gemini_api_key', None)
            st.session_state.pop('gemini_model', None)
            st.rerun()
    try:
        if user['role'] == 'Customer':
            render_customer(DB_PATH, user)
        elif user['role'] == 'Support Agent':
            queue_tab, lab_tab = st.tabs(['Human support queue', 'Agent Lab'])
            with queue_tab:
                render_agent(DB_PATH, user)
            with lab_tab:
                render_lab()
        elif user['role'] == 'Admin':
            admin_tab, queue_tab, chat_tab, lab_tab = st.tabs(
                ['Admin dashboard', 'Human support queue', 'Support chat preview', 'Agent Lab']
            )
            with lab_tab:
                render_lab()
            with admin_tab:
                render_admin(DB_PATH, user)
            with queue_tab:
                render_agent(DB_PATH, user)
            with chat_tab:
                render_customer(DB_PATH, user)
        else:
            st.error('Unknown account role. Contact an administrator.')
    except PermissionError:
        st.error('You do not have permission to access this workspace.')
