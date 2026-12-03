import { DatePipe, DecimalPipe, NgClass, NgFor, NgIf } from '@angular/common';
import { Component, Input } from '@angular/core';
import { ExplanationIssue, ExplanationOut } from '../../core/models/api.models';
import { StatusBadgeComponent } from '../../shared/components/status-badge.component';

const ISSUE_LABELS: Record<string, string> = {
  number_not_in_evidence: 'Nombre absent de la preuve',
  causal_claim: 'Cause présentée comme un fait',
  unknown_source_reference: 'Source citée inexistante',
  reliability_not_in_evidence: 'Fiabilité absente de la preuve',
  reliability_number_not_in_track_record: "Nombre de fiabilité absent de l'historique",
};

/**
 * Affichage d'une explication (composant « de présentation » : il reçoit tout par @Input et n'appelle pas l'API).
 * Il distingue clairement : texte généré, alertes du validateur, sources documentaires et leurs citations.
 */
@Component({
  selector: 'app-explanation-view',
  imports: [NgIf, NgFor, NgClass, DatePipe, DecimalPipe, StatusBadgeComponent],
  templateUrl: './explanation-view.component.html',
  styleUrl: './explanation-view.component.scss',
})
export class ExplanationViewComponent {
  @Input({ required: true }) explanation!: ExplanationOut;

  issueLabel(issue: ExplanationIssue): string {
    return ISSUE_LABELS[issue.code] ?? issue.code;
  }

  get hasContent(): boolean {
    return this.explanation.status === 'ok' || this.explanation.status === 'ok_with_issues';
  }

  get failed(): boolean {
    return this.explanation.status === 'provider_error' || this.explanation.status === 'validation_error';
  }
}
