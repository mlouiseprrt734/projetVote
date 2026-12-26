import hmac
import math
import time
from flask import has_request_context, jsonify, request, session
from app import db
from app.controllers.totp_controller import generate_totp, get_totp_secret
from app.models.autorise import Autorise
from app.models.lieu_model import Lieu

MAX_VOTING_RADIUS_METERS = 100
# Délai pour voter après la preuve de présence (secondes)
DUREE_PREUVE_PRESENCE = 180

##Contrôle de présence##
def verify_presence():
    if not has_request_context():
        return jsonify({"error": "Erreur"}), 400

    try:
        code_valid = is_code_valid()
    except ValueError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 503

    if not code_valid:
        return jsonify({
            "success": False, 
            "error": "Code invalide."
        }), 400

    if not is_within_voting_radius():
        return jsonify({
            "success": False, 
            "error": "Votre localisation ne correspond pas à celle de votre lieu de vote."
        }), 400

    if not is_connected_to_site_network():
        return jsonify({
            "success": False, 
            "error": "Vous n'êtes pas connecté au réseau Wifi de votre lieu de vote."
        }), 400

    # Les trois contrôles ont réussi : la preuve est gardée en session, le temps de voter
    # (vote_controller.voter la consomme).
    session["presence_validee_jusqua"] = int(time.time()) + DUREE_PREUVE_PRESENCE
    return jsonify({"message": "Votre présence a bien été confirmée."}), 200



##Code TOTP##
def is_code_valid():
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or 'code' not in data:
        return False

    user_code = data['code']
    if (
        not isinstance(user_code, str)
        or len(user_code) != 6
        or not user_code.isascii()
        or not user_code.isdigit()
    ):
        return False

    secret = get_totp_secret()
    expected_code = generate_totp(secret)
    return hmac.compare_digest(user_code, expected_code)



##Localisation##
#calcule la distance entre la position de l'électeur et celle du site avec la Haversine Formula
def get_distance(lat_user, lon_user, lat_site, lon_site):
    lat_user = float(lat_user)
    lon_user = float(lon_user)
    lat_site = float(lat_site)
    lon_site = float(lon_site)

    R = 6371e3 
    phi1 = math.radians(lat_user)
    phi2 = math.radians(lat_site)
    d_phi = math.radians(lat_site - lat_user)
    d_lambda = math.radians(lon_site - lon_user)

    a = (math.sin(d_phi / 2) ** 2 +
         math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2)
    a = min(1.0, max(0.0, a))
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c



def is_within_voting_radius():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return False

    try:
        user_lat = float(data['latitude'])
        user_lng = float(data['longitude'])
    except (KeyError, TypeError, ValueError):
        return False

    scrutin_id = data.get('idscrutin')
    if (
        not math.isfinite(user_lat)
        or not math.isfinite(user_lng)
        or not -90 <= user_lat <= 90
        or not -180 <= user_lng <= 180
        or isinstance(scrutin_id, bool)
        or not isinstance(scrutin_id, int)
        or scrutin_id <= 0
    ):
        return False

    lieux = (
        db.session.query(Lieu)
        .join(Autorise, Lieu.idlieu == Autorise.idlieu)
        .filter(Autorise.idscrutin == scrutin_id)
        .all()
    )

    return any(
        lieu.latitude is not None
        and lieu.longitude is not None
        and get_distance(user_lat, user_lng, lieu.latitude, lieu.longitude)
        <= MAX_VOTING_RADIUS_METERS
        for lieu in lieux
    )


##Connexion réseau
def is_connected_to_site_network():
    user_ip = request.remote_addr

    #adresse IP localhost
    if user_ip == "127.0.0.1" :
        return True
    else:
        return False

