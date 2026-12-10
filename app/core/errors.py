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
    detail = "Photo introuvable."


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
