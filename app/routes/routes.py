from flask import Blueprint
from ..controllers import main_controller, presence_control_controller, totp_controller, electeurs_controller, auth_controller, organisation_controller, participants_scrutin_controller, resultats_scrutin_controller, vote_controller

bp = Blueprint("main",__name__)

bp.add_url_rule("/", "homepage", main_controller.homepage, methods=["GET", "POST"])
bp.add_url_rule("/loginpage", "loginpage", main_controller.loginpage)
bp.add_url_rule("/registerpage", "registerpage", main_controller.registerpage)
bp.add_url_rule("/navigation", "navigation", main_controller.navigation)
bp.add_url_rule("/ballotpage", "ballotpage", main_controller.ballotpage)
bp.add_url_rule("/voteballotpage/<int:idscrutin>", "voteballotpage", main_controller.voteballotpage)

#routes de gestion du scrutin
bp.add_url_rule("/organisationpage", "organisationpage", organisation_controller.organisationpage)
bp.add_url_rule("/detailscrutin/<int:idscrutin>", "detailscrutin", organisation_controller.detailscrutin)
bp.add_url_rule("/creationscrutin","creationscrutin",organisation_controller.creationscrutin,methods=["GET", "POST"],)
bp.add_url_rule("/updatescrutin/<int:idscrutin>", "updatescrutin", organisation_controller.updatescrutin, methods=["GET", "POST"])

bp.add_url_rule("/RGPDpage", "RGPDpage", main_controller.RGPDpage)
bp.add_url_rule("/parametrescrutin/<int:idscrutin>", "parametrescrutin", organisation_controller.updatescrutin, methods=["GET", "POST"])
bp.add_url_rule("/resultspage", "resultspage",  resultats_scrutin_controller.afficher_mes_scrutins,methods=["GET"])
bp.add_url_rule("/electeurs","electeurs", electeurs_controller.get_electeurs,methods=["GET"])

#gestion des électeurs associés à un scrutin
bp.add_url_rule("/detailscrutin/<int:idscrutin>/electeurs/ajouter","ajouter_electeur", participants_scrutin_controller.ajouter_electeur,methods=["POST"])
bp.add_url_rule("/detailscrutin/<int:idscrutin>/electeurs/<int:idelecteur>/modifier","modifier_electeur", participants_scrutin_controller.modifier_electeur, methods=["POST"])
bp.add_url_rule("/detailscrutin/<int:idscrutin>/electeurs/<int:idelecteur>/supprimer", "supprimer_electeur",participants_scrutin_controller.supprimer_electeur,methods=["POST"])
bp.add_url_rule("/mes-scrutins-votes", "mes_scrutins_votes", resultats_scrutin_controller.afficher_mes_scrutins,methods=["GET"])

#afficher la liste des électeurs d'un scrutin
bp.add_url_rule("/detailscrutin/<int:idscrutin>/electeurs", "afficher_participants_scrutin", participants_scrutin_controller.afficher_participants_scrutin, methods=["GET"])

#contrôle de présence (un scrutin à la fois)
bp.add_url_rule("/presence-control/<int:idscrutin>", "presence_control", main_controller.presence_control)
bp.add_url_rule("/verify-presence", "verify_presence", presence_control_controller.verify_presence, methods=["POST"])

# Afficher les résultats d'un scrutin
bp.add_url_rule("/detailscrutin/<int:idscrutin>/resultats","afficher_resultats_scrutin",resultats_scrutin_controller.afficher_resultats_organisateur,methods=["GET"])
#résultats d'un scrutin pour l'électeur (publiés après dépouillement)
bp.add_url_rule("/scrutins-perso/<int:idscrutin>/resultats","resultats_electeur",resultats_scrutin_controller.afficher_resultats_scrutin,methods=["GET"])

#route pour l'affichage du code TOTP
bp.add_url_rule("/displayTOTP", "displayTOTP", main_controller.displayTOTP)
#route pour le TOTP
bp.add_url_rule("/totp", "totp", totp_controller.get_totp)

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
