#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
강의장 녹화 파일 업로드

- 녹화 폴더에서 새 파일 감지
- rclone으로 서버 업로드 (진행률 표시)
- 서버에 업로드 완료 알림
- 업로드 완료 파일 이동

사용법:
  python upload_recording.py          # 대화형 모드
  python upload_recording.py --auto   # 자동 모드 (작업 스케줄러용)
"""

import os
import re
import sys
import time
import shutil
import logging
import argparse
import subprocess
import yaml
import requests
from pathlib import Path
from datetime import datetime

# 설정 파일 경로
SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "config.yaml"
LOG_DIR = SCRIPT_DIR / "logs"

# 로깅 설정
def setup_logging(auto_mode=False):
    """로깅 설정"""
    LOG_DIR.mkdir(exist_ok=True)

    log_file = LOG_DIR / f"upload_{datetime.now().strftime('%Y%m%d')}.log"

    handlers = [logging.FileHandler(log_file, encoding='utf-8')]
    if not auto_mode:
        handlers.append(logging.StreamHandler())

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=handlers
    )
    return logging.getLogger(__name__)


def load_config():
    """설정 로드"""
    if not CONFIG_PATH.exists():
        print("✗ 설정 파일이 없습니다. init_config.py를 먼저 실행해주세요.")
        print("\n  python init_config.py")
        sys.exit(1)

    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def verify_api_key(config):
    """
    업로드 전 API 키 검증
    Returns: (success, message)
    """
    api_key = config.get('api_key', '')
    server_url = config.get('server_url', '')

    if not api_key:
        return False, "API 키가 설정되지 않았습니다."

    if not server_url:
        return False, "서버 URL이 설정되지 않았습니다."

    try:
        response = requests.get(
            f"{server_url}/lmsweb/api/client/verify",
            params={"api_key": api_key},
            timeout=10
        )
        data = response.json()

        if data.get('success') and data.get('valid'):
            return True, f"인증 완료: {data.get('classroom_name', '')}"
        else:
            return False, data.get('error', '유효하지 않은 API 키입니다.')

    except requests.exceptions.ConnectionError:
        return False, "서버에 연결할 수 없습니다. 네트워크를 확인하세요."
    except requests.exceptions.Timeout:
        return False, "서버 응답 시간 초과"
    except Exception as e:
        return False, f"인증 오류: {str(e)}"


def get_new_files(config):
    """업로드할 새 파일 목록"""
    recording_folder = config['recording_folder']
    uploaded_folder = config.get('uploaded_folder', os.path.join(recording_folder, 'uploaded'))
    extensions = config.get('extensions', ['.mp4', '.mkv'])

    # 업로드 완료 폴더 생성
    os.makedirs(uploaded_folder, exist_ok=True)

    # 이미 업로드된 파일 목록
    uploaded_files = set()
    if os.path.exists(uploaded_folder):
        uploaded_files = set(os.listdir(uploaded_folder))

    # 새 파일 찾기
    new_files = []
    for file in os.listdir(recording_folder):
        file_path = os.path.join(recording_folder, file)

        # 파일인지 확인
        if not os.path.isfile(file_path):
            continue

        # 확장자 확인
        ext = os.path.splitext(file)[1].lower()
        if ext not in extensions:
            continue

        # 이미 업로드된 파일 제외
        if file in uploaded_files:
            continue

        # 파일이 아직 쓰기 중인지 확인 (최근 수정 시간)
        mtime = os.path.getmtime(file_path)
        if time.time() - mtime < 60:  # 1분 이내 수정된 파일은 건너뜀
            print(f"  건너뜀 (쓰기 중): {file}")
            continue

        new_files.append({
            'name': file,
            'path': file_path,
            'size': os.path.getsize(file_path)
        })

    return new_files


def format_size(size_bytes):
    """파일 크기 포맷"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}PB"


def send_progress(config, file_name, file_size, percent, speed, eta, status='uploading'):
    """서버에 진행률 전송"""
    try:
        requests.post(
            f"{config['server_url']}/lmsweb/api/client/progress",
            json={
                'api_key': config['api_key'],
                'file_name': file_name,
                'file_size': file_size,
                'percent': percent,
                'speed': speed,
                'eta': eta,
                'status': status
            },
            timeout=5
        )
    except:
        pass  # 진행률 전송 실패해도 업로드 계속


def upload_with_rclone(config, file_info):
    """rclone으로 파일 업로드 (SFTP)"""
    file_name = file_info['name']
    file_path = file_info['path']
    file_size = file_info['size']

    course_name = config.get('course_name', '')
    remote_name = config.get('rclone', {}).get('remote_name', 'lms-sftp')
    bandwidth_limit = config.get('rclone', {}).get('bandwidth_limit', '0')
    sftp_path = config.get('sftp', {}).get('path', '/mnt/data/KDT/녹화영상')

    # 과정명에서 폴더명 추출 (예: "KDT 언어지능 7기" → "언어지능7차")
    # upload_configs 테이블의 folder_name과 매칭되어야 함
    folder_name = config.get('folder_name', course_name)

    # 원격 경로: /mnt/data/KDT/녹화영상/{과정폴더}/
    remote_path = f"{remote_name}:{sftp_path}/{folder_name}/"

    # rclone 명령어
    cmd = [
        'rclone', 'copy',
        file_path,
        remote_path,
        '--progress',
        '--stats-one-line',
        '--stats', '2s',
        '-v'
    ]

    if bandwidth_limit and bandwidth_limit != '0':
        cmd.extend(['--bwlimit', bandwidth_limit])

    print(f"\n업로드 시작: {file_name}")
    print(f"  크기: {format_size(file_size)}")
    print(f"  대상: {remote_path}")
    print("-" * 50)

    # 진행률 정규식
    # Transferred:   1.234 GiB / 5.678 GiB, 22%, 45.6 MiB/s, ETA 1m30s
    progress_pattern = re.compile(
        r'Transferred:\s+[\d.]+\s+\w+\s*/\s*[\d.]+\s+\w+,\s*(\d+)%,\s*([\d.]+\s*\w+/s),\s*ETA\s*(\S+)'
    )

    last_progress_time = 0
    last_percent = -1

    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )

        for line in process.stdout:
            match = progress_pattern.search(line)
            if match:
                percent = int(match.group(1))
                speed = match.group(2)
                eta = match.group(3)

                # 콘솔 출력
                bar_width = 30
                filled = int(bar_width * percent / 100)
                bar = '█' * filled + '░' * (bar_width - filled)
                print(f"\r  [{bar}] {percent}% | {speed} | ETA: {eta}    ", end='', flush=True)

                # 서버에 진행률 전송 (5초마다 또는 퍼센트 변경 시)
                current_time = time.time()
                if current_time - last_progress_time >= 5 or percent != last_percent:
                    send_progress(config, file_name, file_size, percent, speed, eta)
                    last_progress_time = current_time
                    last_percent = percent

        process.wait()
        print()  # 줄바꿈

        if process.returncode == 0:
            return True, f"{remote_path}{file_name}"
        else:
            return False, f"rclone 오류 (코드: {process.returncode})"

    except FileNotFoundError:
        return False, "rclone이 설치되지 않았습니다. https://rclone.org/downloads/"
    except Exception as e:
        return False, str(e)


def notify_complete(config, file_info, remote_path):
    """서버에 업로드 완료 알림"""
    try:
        response = requests.post(
            f"{config['server_url']}/lmsweb/api/client/upload-complete",
            json={
                'api_key': config['api_key'],
                'file_name': file_info['name'],
                'file_size': file_info['size'],
                'remote_path': remote_path
            },
            timeout=30
        )
        data = response.json()
        return data.get('success', False), data.get('file_id')
    except Exception as e:
        return False, str(e)


def move_to_uploaded(config, file_info):
    """업로드 완료 파일 이동"""
    uploaded_folder = config.get('uploaded_folder')
    if not uploaded_folder:
        return

    os.makedirs(uploaded_folder, exist_ok=True)
    src = file_info['path']
    dst = os.path.join(uploaded_folder, file_info['name'])

    try:
        shutil.move(src, dst)
        print(f"  파일 이동됨: {uploaded_folder}")
    except Exception as e:
        print(f"  파일 이동 실패: {e}")


def main():
    # 명령행 인자 파싱
    parser = argparse.ArgumentParser(description='강의장 녹화 파일 업로드')
    parser.add_argument('--auto', action='store_true', help='자동 모드 (작업 스케줄러용)')
    args = parser.parse_args()

    auto_mode = args.auto
    logger = setup_logging(auto_mode)

    if not auto_mode:
        print("=" * 60)
        print("     강의장 녹화 파일 업로드")
        print("=" * 60)
        print()

    logger.info("=" * 40)
    logger.info("업로드 작업 시작")

    # 설정 로드
    config = load_config()

    logger.info(f"강의장: {config['classroom_name']}")
    logger.info(f"과정: {config.get('course_name', config['config_id'])}")
    logger.info(f"녹화 폴더: {config['recording_folder']}")

    if not auto_mode:
        print(f"강의장: {config['classroom_name']}")
        print(f"과정: {config.get('course_name', config['config_id'])}")
        print(f"녹화 폴더: {config['recording_folder']}")
        print()

    # API 키 검증 (업로드 전 필수)
    if not auto_mode:
        print("서버 인증 확인 중...")

    auth_success, auth_message = verify_api_key(config)

    if not auth_success:
        logger.error(f"인증 실패: {auth_message}")
        if not auto_mode:
            print(f"\n✗ 인증 실패: {auth_message}")
            print("  API 키가 유효하지 않거나 서버에 연결할 수 없습니다.")
            print("  init_config.py를 실행하여 설정을 확인하세요.")
        return

    logger.info(f"인증 성공: {auth_message}")
    if not auto_mode:
        print(f"✓ {auth_message}")
        print()

    # 새 파일 찾기
    if not auto_mode:
        print("새 파일 검색 중...")
    new_files = get_new_files(config)

    if not new_files:
        logger.info("업로드할 새 파일 없음")
        if not auto_mode:
            print("\n업로드할 새 파일이 없습니다.")
        return

    logger.info(f"발견된 파일: {len(new_files)}개")
    for f in new_files:
        logger.info(f"  - {f['name']} ({format_size(f['size'])})")

    if not auto_mode:
        print(f"\n발견된 파일: {len(new_files)}개")
        for f in new_files:
            print(f"  - {f['name']} ({format_size(f['size'])})")

        # 대화형 모드에서만 확인
        print()
        confirm = input("업로드를 시작할까요? (Y/n): ").strip().lower()
        if confirm == 'n':
            print("취소되었습니다.")
            logger.info("사용자가 취소함")
            return

    # 업로드 시작
    success_count = 0
    fail_count = 0

    for file_info in new_files:
        logger.info(f"업로드 시작: {file_info['name']}")

        # 업로드
        success, result = upload_with_rclone(config, file_info)

        if success:
            logger.info(f"업로드 완료: {file_info['name']}")
            if not auto_mode:
                print(f"✓ 업로드 완료: {file_info['name']}")

            # 서버에 완료 알림
            send_progress(config, file_info['name'], file_info['size'], 100, '', '', 'completed')
            notify_success, file_id = notify_complete(config, file_info, result)

            if notify_success:
                logger.info(f"서버 등록 완료 (ID: {file_id})")
                if not auto_mode:
                    print(f"  서버 등록 완료 (ID: {file_id})")
            else:
                logger.warning(f"서버 등록 실패: {file_id}")
                if not auto_mode:
                    print(f"  서버 등록 실패: {file_id}")

            # 파일 이동
            move_to_uploaded(config, file_info)
            success_count += 1
        else:
            logger.error(f"업로드 실패: {file_info['name']} - {result}")
            if not auto_mode:
                print(f"✗ 업로드 실패: {file_info['name']}")
                print(f"  오류: {result}")
            send_progress(config, file_info['name'], file_info['size'], 0, '', '', 'error')
            fail_count += 1

    # 결과 요약
    logger.info(f"작업 완료: {success_count}개 성공, {fail_count}개 실패")
    logger.info("=" * 40)

    if not auto_mode:
        print()
        print("=" * 60)
        print(f"  완료: {success_count}개 성공, {fail_count}개 실패")
        print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n취소되었습니다.")
        sys.exit(1)
    except Exception as e:
        logging.exception(f"예기치 않은 오류: {e}")
        sys.exit(1)
