import numpy as np


def distance(p1: tuple, p2: tuple) -> float:
    """Euclidean distance between two 3D points."""
    return np.linalg.norm(np.array(p1) - np.array(p2))


def finger_curl_ratio(landmarks: list, finger_tip_idx: int, finger_mcp_idx: int) -> float:
    """
    Calculate how curled a finger is.
    Returns 0.0 (fully curled) to 1.0 (fully extended).

    Landmarks indices per finger:
      Thumb:  CMC=1, MCP=2, IP=3, TIP=4
      Index:  MCP=5, PIP=6, DIP=7, TIP=8
      Middle: MCP=9, PIP=10, DIP=11, TIP=12
      Ring:   MCP=13, PIP=14, DIP=15, TIP=16
      Pinky:  MCP=17, PIP=18, DIP=19, TIP=20
    """
    tip = np.array(landmarks[finger_tip_idx])
    mcp = np.array(landmarks[finger_mcp_idx])

    # Intermediate joints
    pip = np.array(landmarks[finger_mcp_idx + 1])
    dip = np.array(landmarks[finger_mcp_idx + 2])

    direct_distance = np.linalg.norm(tip - mcp)
    bone_chain_length = (
        np.linalg.norm(pip - mcp)
        + np.linalg.norm(dip - pip)
        + np.linalg.norm(tip - dip)
    )

    if bone_chain_length == 0:
        return 0.0

    return direct_distance / bone_chain_length


def thumb_curl_ratio(landmarks: list) -> float:
    """Special curl ratio for thumb (different bone structure)."""
    tip = np.array(landmarks[4])
    cmc = np.array(landmarks[1])
    mcp = np.array(landmarks[2])
    ip = np.array(landmarks[3])

    direct = np.linalg.norm(tip - cmc)
    chain = (
        np.linalg.norm(mcp - cmc)
        + np.linalg.norm(ip - mcp)
        + np.linalg.norm(tip - ip)
    )

    if chain == 0:
        return 0.0

    return direct / chain


def finger_spread_angle(landmarks: list, finger1_tip: int, finger1_mcp: int,
                        finger2_tip: int, finger2_mcp: int) -> float:
    """Angle between two fingers (in radians) using MCP-to-TIP vectors."""
    vec1 = np.array(landmarks[finger1_tip]) - np.array(landmarks[finger1_mcp])
    vec2 = np.array(landmarks[finger2_tip]) - np.array(landmarks[finger2_mcp])

    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)

    if norm1 == 0 or norm2 == 0:
        return 0.0

    cos_angle = np.clip(np.dot(vec1, vec2) / (norm1 * norm2), -1.0, 1.0)
    return np.arccos(cos_angle)


def extract_finger_features(landmarks: list) -> np.ndarray:
    """
    Extract a feature vector from hand landmarks for chord recognition.

    Returns array of:
      [thumb_curl, index_curl, middle_curl, ring_curl, pinky_curl,
       spread_thumb_index, spread_index_middle, spread_middle_ring, spread_ring_pinky]
    """
    curls = [
        thumb_curl_ratio(landmarks),
        finger_curl_ratio(landmarks, 8, 5),    # index
        finger_curl_ratio(landmarks, 12, 9),   # middle
        finger_curl_ratio(landmarks, 16, 13),  # ring
        finger_curl_ratio(landmarks, 20, 17),  # pinky
    ]

    spreads = [
        finger_spread_angle(landmarks, 4, 1, 8, 5),     # thumb-index
        finger_spread_angle(landmarks, 8, 5, 12, 9),    # index-middle
        finger_spread_angle(landmarks, 12, 9, 16, 13),  # middle-ring
        finger_spread_angle(landmarks, 16, 13, 20, 17), # ring-pinky
    ]

    return np.array(curls + spreads, dtype=np.float32)
