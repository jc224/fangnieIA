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
