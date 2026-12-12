class AppError(Exception):
    status_code = 400
    detail = "Requête invalide."


class NotAuthenticated(AppError):
    status_code = 401
    detail = "Connexion requise."


class InvalidCode(AppError):
    status_code = 401
    detail = "Code incorrect ou expiré."


class InvalidCsrfToken(AppError):
    status_code = 403
    detail = "Jeton de sécurité invalide."


class Forbidden(AppError):
    status_code = 403
    detail = "Accès non autorisé."


class ApprovalNotFound(AppError):
    status_code = 404
    detail = "Demande introuvable."


class ApprovalNotPending(AppError):
    status_code = 409
    detail = "Cette demande n'est plus en attente."


class TemplateNotEditable(AppError):
    status_code = 409
    detail = "Un modèle de message approuvé ne peut pas être modifié."


class InvalidOAuthState(AppError):
    detail = "La demande de connexion a expiré. Recommencez."


class InvalidWebhook(AppError):
    detail = "Notification illisible."


class SocialAccountTaken(AppError):
    status_code = 409
    detail = "Ce compte est déjà relié à un autre espace."


class SocialConnectionFailed(AppError):
    status_code = 502
    detail = "La connexion au réseau social a échoué."


class ConnectorUnavailable(AppError):
    status_code = 503
    detail = "Ce service externe n'est pas configuré."


class ProfileIncomplete(AppError):
    status_code = 409
    detail = "Renseignez d'abord votre activité dans les réglages."


class WeekAlreadyPlanned(AppError):
    status_code = 409
    detail = "Les brouillons de cette période existent déjà."


class AgentHandoff(AppError):
    status_code = 502
    detail = "L'assistant n'a pas pu terminer cette tâche. Reprenez-la à la main ou réessayez."


class BudgetExceeded(AppError):
    status_code = 429
    detail = "Le plafond mensuel de l'assistant est atteint."


class LlmRefused(AppError):
    status_code = 502
    detail = "L'assistant n'a pas pu répondre à cette demande."


class LlmUnavailable(AppError):
    status_code = 503
    detail = "L'assistant est momentanément indisponible."


class TooManyCodes(AppError):
    status_code = 429
    detail = "Trop de codes demandés. Réessayez dans une heure."


class MessagingUnavailable(AppError):
    status_code = 503
    detail = "L'envoi de messages n'est pas disponible."


class PostNotFound(AppError):
    status_code = 404
    detail = "Publication introuvable."


class MediaNotFound(AppError):
    status_code = 404
    detail = "Fichier introuvable."


class PostNotEditable(AppError):
    status_code = 409
    detail = "Cette publication n'est plus modifiable."


class UnsupportedPlatform(AppError):
    status_code = 409
    detail = "La publication sur ce réseau n'est pas encore disponible."


class NoPageConnected(AppError):
    status_code = 409
    detail = "Connectez d'abord une page Facebook."


class PageChoiceRequired(AppError):
    status_code = 409
    detail = "Choisissez la page Facebook."


class InvalidPhoto(AppError):
    detail = "Photo refusée : JPEG ou PNG de 4 Mo au plus."


class InvalidVideo(AppError):
    detail = "Vidéo refusée : fichier MP4 ou MOV lisible attendu."


class VideoTooLarge(AppError):
    status_code = 413
    detail = "Vidéo trop lourde."


class VideoRequired(AppError):
    status_code = 409
    detail = "Importez d'abord la vidéo."


class NoTikTokConnected(AppError):
    status_code = 409
    detail = "Connectez d'abord un compte TikTok."


class TikTokOptionsRefused(AppError):
    status_code = 409

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


TIKTOK_MESSAGES = {
    "spam_risk_too_many_posts": "TikTok : limite de publications du jour atteinte.",
    "spam_risk_user_banned_from_posting": "TikTok interdit à ce compte de publier.",
    "reached_active_user_cap": "TikTok : quota du jour de l'application atteint.",
    "unaudited_client_can_only_post_to_private_accounts": (
        "Application non auditée : passez le compte TikTok en privé ou partagez à la main."
    ),
    "access_token_invalid": "Reconnectez le compte TikTok.",
    "scope_not_authorized": "Reconnectez le compte TikTok en autorisant la publication.",
}


class TikTokRefused(AppError):
    status_code = 502

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.detail = TIKTOK_MESSAGES.get(code, "TikTok a refusé la demande.")


class ProductNotFound(AppError):
    status_code = 404
    detail = "Produit introuvable au catalogue."


class DuplicateProduct(AppError):
    status_code = 409
    detail = "Un produit porte déjà ce nom."


class InvalidCsv(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class ProspectNotFound(AppError):
    status_code = 404
    detail = "Prospect introuvable."


class QuoteNotFound(AppError):
    status_code = 404
    detail = "Devis introuvable."


class PdfUnavailable(AppError):
    status_code = 503
    detail = "La création de PDF n'est pas disponible sur ce serveur."


class PaymentProviderFailed(AppError):
    status_code = 502
    detail = "La demande à Djomy a échoué."


class PaymentNotAllowed(AppError):
    status_code = 409

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InvoiceNotFound(AppError):
    status_code = 404
    detail = "Facture introuvable."


class SubscriptionSuspended(AppError):
    status_code = 402
    detail = "Abonnement impayé : les agents sont suspendus jusqu'au paiement."


class StageMoveRefused(AppError):
    status_code = 409
    detail = "Ce changement d'étape n'est pas possible."


class TaskNotFound(AppError):
    status_code = 404
    detail = "Tâche introuvable."
