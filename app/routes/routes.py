from flask import Blueprint
from ..controllers import main_controller, presence_control_controller, totp_controller, electeurs_controller, auth_controller, organisation_controller, vote_controller

bp = Blueprint("main",__name__)

bp.add_url_rule("/", "homepage", main_controller.homepage, methods=["GET", "POST"])
bp.add_url_rule("/loginpage", "loginpage", main_controller.loginpage)
bp.add_url_rule("/registerpage", "registerpage", main_controller.registerpage)
bp.add_url_rule("/navigation", "navigation", main_controller.navigation)
bp.add_url_rule("/ballotpage", "ballotpage", main_controller.ballotpage)
bp.add_url_rule("/resultspage", "resultspage", main_controller.resultspage)
bp.add_url_rule("/organisationpage", "organisationpage", organisation_controller.organisationpage)
bp.add_url_rule("/detailscrutin/<int:idscrutin>", "detailscrutin", organisation_controller.detailscrutin)
bp.add_url_rule("/creationscrutin", "creationscrutin", main_controller.creationscrutin)
bp.add_url_rule("/RGPDpage", "RGPDpage", main_controller.RGPDpage)
bp.add_url_rule("/parametrescrutin/<int:idscrutin>", "parametrescrutin", organisation_controller.parametrescrutin, methods=["GET", "POST"])



#contrôle de présence
bp.add_url_rule("/presence-control", "presence_control", main_controller.presence_control)
bp.add_url_rule("/verify-presence", "verify_presence", presence_control_controller.verify_presence, methods=["POST"])

#route séparée pour l'affichage du code TOTP
bp.add_url_rule("/displayTOTP", "displayTOTP", main_controller.displayTOTP)

#routes pour l'authentification par passkey
bp.add_url_rule("/register/begin", "register_begin", auth_controller.register_begin, methods=["POST"])
bp.add_url_rule("/register/complete", "register_complete", auth_controller.register_complete, methods=["POST"])
bp.add_url_rule("/login/begin", "login_begin", auth_controller.login_begin, methods=["POST"])
bp.add_url_rule("/login/complete", "login_complete", auth_controller.login_complete, methods=["POST"])

#route pour le TOTP
bp.add_url_rule("/totp", "totp", totp_controller.get_totp)

#enregistrement du vote : bulletin chiffré sur le téléphone, urne sans identité, registre public
bp.add_url_rule("/vote/scrutins", "vote_scrutins", vote_controller.mes_scrutins, methods=["GET"])
bp.add_url_rule("/vote/scrutin/<int:idscrutin>/cles", "vote_cles", vote_controller.cles_scrutin, methods=["GET"])
bp.add_url_rule("/vote", "voter", vote_controller.voter, methods=["POST"])
bp.add_url_rule("/vote/registre/<int:idscrutin>", "vote_registre", vote_controller.registre, methods=["GET"])
bp.add_url_rule("/verifier-recu", "verifier_recu", vote_controller.verifier_recu, methods=["GET"])
#espace vérificateur : dépouillement dans le navigateur, publication protégée par un défi
bp.add_url_rule("/verificateur", "verificateur", vote_controller.verificateur, methods=["GET"])
bp.add_url_rule("/verificateur/<int:idscrutin>/defi", "verificateur_defi", vote_controller.defi_publication, methods=["GET"])
bp.add_url_rule("/verificateur/<int:idscrutin>/publier", "verificateur_publier", vote_controller.publier, methods=["POST"])
#résultats pour l'organisateur : uniquement après la clôture et le dépouillement
bp.add_url_rule("/detailscrutin/<int:idscrutin>/resultats", "afficher_resultats_scrutin", vote_controller.resultats_organisateur, methods=["GET"])

#route pour récupérer les électeurs
bp.add_url_rule('/electeurs', "electeurs", electeurs_controller.get_electeurs, methods=["GET"])
