#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
강의장 클라이언트 초기 설정

- config.yaml이 있으면: 설정 수정 모드
- config.yaml이 없으면: URL 설정 또는 수동 설정 안내
"""

import os
import sys
import yaml
import requests
from pathlib import Path

# 설정 파일 경로
CONFIG_PATH = Path(__file__).parent / "config.yaml"
DEFAULT_SERVER_URL = "https://mp.smhrd.or.kr"


def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def print_header(title="강의장 녹화 업로드 클라이언트"):
    clear_screen()
    print("=" * 60)
    print(f"     {title}")
    print("=" * 60)
    print()


def load_config():
    """설정 로드"""
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    return None


def save_config(config):
    """설정 저장"""
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        yaml.dump(config, allow_unicode=True, default_flow_style=False, sort_keys=False, stream=f)
    print(f"\n✓ 설정이 저장되었습니다: {CONFIG_PATH}")


def get_input(prompt, default=None):
    """입력 받기 (기본값 지원)"""
    if default:
        result = input(f"{prompt} [{default}]: ").strip()
        return result if result else default
    return input(f"{prompt}: ").strip()


def select_from_list(items, prompt, display_func=None):
    """목록에서 선택"""
    print(f"\n{prompt}")
    print("-" * 40)

    for i, item in enumerate(items, 1):
        if display_func:
            display = display_func(item)
        else:
            display = str(item)
        print(f"  {i}. {display}")

    print()
    while True:
        try:
            choice = int(input("선택 (번호): "))
            if 1 <= choice <= len(items):
                return items[choice - 1]
            print("잘못된 번호입니다. 다시 선택해주세요.")
        except ValueError:
            print("숫자를 입력해주세요.")


def fetch_configs(server_url, api_key=None):
    """서버에서 과정 목록 조회"""
    try:
        if api_key:
            response = requests.get(
                f"{server_url}/lmsweb/api/client/verify",
                params={"api_key": api_key},
                timeout=30
            )
        else:
            return None

        data = response.json()
        if data.get('success'):
            return data.get('configs', [])
        return None
    except:
        return None


def edit_config_menu(config):
    """설정 수정 메뉴"""
    while True:
        print_header("설정 수정")

        print("현재 설정:")
        print("-" * 40)
        print(f"  1. 강의장 이름: {config.get('classroom_name', 'N/A')}")
        print(f"  2. 과정: {config.get('course_name', 'N/A')} (ID: {config.get('config_id', 'N/A')})")
        print(f"  3. 녹화 폴더: {config.get('recording_folder', 'N/A')}")
        print(f"  4. 업로드 완료 폴더: {config.get('uploaded_folder', 'N/A')}")
        print(f"  5. 서버 URL: {config.get('server_url', 'N/A')}")
        print(f"  6. rclone 리모트: {config.get('rclone', {}).get('remote_name', 'N/A')}")
        print(f"  7. 대역폭 제한: {config.get('rclone', {}).get('bandwidth_limit', '0')} (0=무제한)")
        print()
        print(f"  API 키: {config.get('api_key', '')[:10]}...{config.get('api_key', '')[-4:]} (변경 불가)")
        print()
        print("-" * 40)
        print("  0. 저장 후 종료")
        print("  q. 저장하지 않고 종료")
        print()

        choice = input("수정할 항목 (번호): ").strip().lower()

        if choice == '0':
            save_config(config)
            return True
        elif choice == 'q':
            print("\n변경 사항이 저장되지 않았습니다.")
            return False
        elif choice == '1':
            # 강의장 이름은 API 키와 연결되어 있으므로 수정 불가 안내
            print("\n⚠️  강의장 이름은 API 키와 연결되어 있어 변경할 수 없습니다.")
            print("    새 강의장으로 설정하려면 config.yaml을 삭제하고 다시 설정하세요.")
            input("\n계속하려면 Enter...")
        elif choice == '2':
            change_course(config)
        elif choice == '3':
            new_folder = get_input("녹화 폴더 경로", config.get('recording_folder', 'C:\\record'))
            config['recording_folder'] = new_folder
            ensure_folder(new_folder)
        elif choice == '4':
            new_folder = get_input("업로드 완료 폴더 경로", config.get('uploaded_folder', 'C:\\record_save'))
            config['uploaded_folder'] = new_folder
            ensure_folder(new_folder)
        elif choice == '5':
            config['server_url'] = get_input("서버 URL", config.get('server_url', DEFAULT_SERVER_URL))
        elif choice == '6':
            if 'rclone' not in config:
                config['rclone'] = {}
            config['rclone']['remote_name'] = get_input("rclone 리모트 이름", config.get('rclone', {}).get('remote_name', 'lms-cloud'))
        elif choice == '7':
            if 'rclone' not in config:
                config['rclone'] = {}
            bw = get_input("대역폭 제한 (0=무제한, 예: 50M)", config.get('rclone', {}).get('bandwidth_limit', '0'))
            config['rclone']['bandwidth_limit'] = bw


def change_course(config):
    """과정 변경"""
    print("\n서버에서 과정 목록을 가져오는 중...")

    configs = fetch_configs(config.get('server_url', DEFAULT_SERVER_URL), config.get('api_key'))

    if not configs:
        print("✗ 과정 목록을 가져올 수 없습니다. 네트워크를 확인하세요.")
        input("\n계속하려면 Enter...")
        return

    selected = select_from_list(
        configs,
        "변경할 과정 선택",
        display_func=lambda c: f"{c['course_name']} ({c.get('folder_name', '')})"
    )

    config['config_id'] = selected['id']
    config['course_name'] = selected['course_name']

    # 서버에도 업데이트
    try:
        requests.post(
            f"{config['server_url']}/lmsweb/api/client/set-config",
            json={"api_key": config['api_key'], "config_id": selected['id']},
            timeout=30
        )
        print(f"\n✓ 과정 변경됨: {selected['course_name']}")
    except:
        print("\n⚠️  서버 업데이트 실패. 로컬 설정만 변경됩니다.")

    input("\n계속하려면 Enter...")


def ensure_folder(folder_path):
    """폴더 존재 확인 및 생성"""
    if not os.path.exists(folder_path):
        create = input(f"\n폴더가 존재하지 않습니다. 생성할까요? (Y/n): ").strip().lower()
        if create != 'n':
            os.makedirs(folder_path, exist_ok=True)
            print(f"✓ 폴더 생성됨: {folder_path}")


def show_no_config_guide():
    """config.yaml이 없을 때 안내"""
    print_header("초기 설정 필요")

    print("config.yaml 파일이 없습니다.")
    print()
    print("설정 방법을 선택하세요:")
    print("-" * 40)
    print("  1. URL로 설정 (권장)")
    print("     - 관리자에게 설정 URL을 받아 브라우저에서 접속")
    print("     - config.yaml 다운로드 후 이 폴더에 복사")
    print()
    print("  2. 수동 설정")
    print("     - 서버 URL, 강의장 이름 직접 입력")
    print()
    print("-" * 40)

    choice = input("\n선택 (1 또는 2): ").strip()

    if choice == '2':
        manual_setup()
    else:
        print("\n" + "=" * 60)
        print("  URL 설정 방법")
        print("=" * 60)
        print("""
1. 관리자에게 설정 URL 요청
   예: https://mp.smhrd.or.kr/lmsweb/client-setup/abc12345

2. 브라우저에서 URL 접속

3. "설정 파일 다운로드" 버튼 클릭

4. 다운로드된 config.yaml을 이 폴더에 복사:
   {}

5. 이 프로그램(init_config.py) 다시 실행
""".format(CONFIG_PATH.parent))
        input("\n완료되면 Enter를 눌러 계속...")

        # 다시 확인
        if CONFIG_PATH.exists():
            print("\n✓ config.yaml이 감지되었습니다!")
            config = load_config()
            if config:
                edit_config_menu(config)
        else:
            print("\n✗ config.yaml이 아직 없습니다. 나중에 다시 실행해주세요.")


def manual_setup():
    """수동 설정"""
    print_header("수동 설정")

    # 1. 서버 URL
    server_url = get_input("서버 URL", DEFAULT_SERVER_URL)

    # 2. 강의장 이름
    classroom_name = get_input("강의장 이름")
    if not classroom_name:
        print("\n✗ 강의장 이름은 필수입니다.")
        return

    # 3. 서버에서 API 키 발급
    print("\n서버에 연결 중...")
    try:
        response = requests.post(
            f"{server_url}/lmsweb/api/client/init",
            json={"classroom_name": classroom_name},
            timeout=30
        )
        data = response.json()

        if not data.get('success'):
            print(f"\n✗ 오류: {data.get('error', '알 수 없는 오류')}")
            return

        api_key = data['api_key']
        configs = data.get('configs', [])

        print(f"\n✓ API 키 발급 완료")
        print(f"  키: {api_key[:10]}...{api_key[-4:]}")

    except Exception as e:
        print(f"\n✗ 서버 연결 실패: {e}")
        return

    # 4. 과정 선택
    if not configs:
        print("\n✗ 등록된 과정이 없습니다.")
        return

    selected = select_from_list(
        configs,
        "업로드할 과정 선택",
        display_func=lambda c: f"{c['course_name']} ({c.get('folder_name', '')})"
    )

    config_id = selected['id']
    course_name = selected['course_name']

    # 서버에 과정 설정
    try:
        requests.post(
            f"{server_url}/lmsweb/api/client/set-config",
            json={"api_key": api_key, "config_id": config_id},
            timeout=30
        )
    except:
        pass

    # 5. 폴더 설정
    print("\n녹화 폴더 설정")
    print("-" * 40)

    recording_folder = get_input("녹화 파일 폴더", "C:\\record")
    ensure_folder(recording_folder)

    uploaded_folder = get_input("업로드 완료 폴더", "C:\\record_save")
    ensure_folder(uploaded_folder)

    # 6. 설정 저장
    config = {
        'api_key': api_key,
        'classroom_name': classroom_name,
        'config_id': config_id,
        'course_name': course_name,
        'recording_folder': recording_folder,
        'uploaded_folder': uploaded_folder,
        'server_url': server_url,
        'extensions': ['.mp4', '.mkv', '.avi', '.mov'],
        'rclone': {
            'remote_name': 'lms-cloud',
            'bandwidth_limit': '0',
        }
    }

    save_config(config)
    print("\n✓ 초기 설정 완료!")


def main():
    config = load_config()

    if config and config.get('api_key'):
        # config.yaml 있음 → 수정 모드
        print_header("설정 관리")
        print("기존 설정이 있습니다.")
        print()
        print(f"  강의장: {config.get('classroom_name', 'N/A')}")
        print(f"  과정: {config.get('course_name', 'N/A')}")
        print(f"  녹화 폴더: {config.get('recording_folder', 'N/A')}")
        print()

        choice = input("설정을 수정하시겠습니까? (y/N): ").strip().lower()
        if choice == 'y':
            edit_config_menu(config)
        else:
            print("\n현재 설정을 유지합니다.")
    else:
        # config.yaml 없음 → 초기 설정
        show_no_config_guide()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n취소되었습니다.")
        sys.exit(1)
