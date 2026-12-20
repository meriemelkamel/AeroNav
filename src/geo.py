"""Fonctions géographiques et atmosphériques (vectorisées numpy)."""
import numpy as np

R_EARTH_KM = 6371.0
KM_PER_NM = 1.852
KT_TO_KMH = 1.852


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def bearing_deg(lat1, lon1, lat2, lon2):
    """Cap vrai initial (0 = nord, 90 = est)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    x = np.sin(lon2 - lon1) * np.cos(lat2)
    y = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(lon2 - lon1)
    return (np.degrees(np.arctan2(x, y)) + 360) % 360


def great_circle_points(lat1, lon1, lat2, lon2, n=100):
    """Points intermédiaires sur l'orthodromie."""
    p1 = np.radians([lat1, lon1]); p2 = np.radians([lat2, lon2])
    d = haversine_km(lat1, lon1, lat2, lon2) / R_EARTH_KM
    f = np.linspace(0, 1, n)
    A = np.sin((1 - f) * d) / np.sin(d); B = np.sin(f * d) / np.sin(d)
    x = A * np.cos(p1[0]) * np.cos(p1[1]) + B * np.cos(p2[0]) * np.cos(p2[1])
    y = A * np.cos(p1[0]) * np.sin(p1[1]) + B * np.cos(p2[0]) * np.sin(p2[1])
    z = A * np.sin(p1[0]) + B * np.sin(p2[0])
    lat = np.degrees(np.arctan2(z, np.sqrt(x ** 2 + y ** 2)))
    lon = np.degrees(np.arctan2(y, x))
    return lat, lon


def isa_speed_of_sound_kt(fl):
    """Vitesse du son (kt) en atmosphère standard ISA au niveau de vol fl."""
    h = np.asarray(fl) * 100 * 0.3048
    T = np.where(h < 11000, 288.15 - 0.0065 * h, 216.65)
    return np.sqrt(1.4 * 287.05 * T) / 0.514444


def mach_to_tas_kt(mach, fl):
    return mach * isa_speed_of_sound_kt(fl)


def ground_speed_kt(tas, course_deg, u, v):
    """Vitesse sol (kt) d'un avion de vitesse propre tas suivant le cap course, vent (u est, v nord)."""
    c = np.radians(course_deg)
    w_along = u * np.sin(c) + v * np.cos(c)     # composante arrière (+) / de face (-)
    w_cross = u * np.cos(c) - v * np.sin(c)
    return np.sqrt(np.maximum(tas ** 2 - w_cross ** 2, 1.0)) + w_along


def wp_id(lat, lon):
    lat, lon = int(round(lat)), int(round(lon))
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"
