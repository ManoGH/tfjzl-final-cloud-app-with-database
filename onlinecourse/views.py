import logging
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .models import Choice, Course, Enrollment, Submission

logger = logging.getLogger(__name__)


def extract_answers(request):
    """Extract selected Choice IDs from POST keys formatted as choice_<id>."""
    submitted_answers = []
    for key in request.POST:
        if key.startswith("choice_"):
            value = request.POST[key]
            try:
                choice_id = int(value)
                submitted_answers.append(choice_id)
            except (TypeError, ValueError):
                logger.warning("Ignoring non-integer choice value for %s: %r", key, value)
    return submitted_answers


@login_required
def submit(request, course_id):
    """Create a Submission for the logged-in user's enrollment and redirect to results."""
    course = get_object_or_404(Course, pk=course_id)
    user = request.user
    enrollment = get_object_or_404(Enrollment, user=user, course=course)

    submission = Submission.objects.create(enrollment=enrollment)
    choice_ids = extract_answers(request)
    if choice_ids:
        choices = Choice.objects.filter(pk__in=choice_ids, question__course=course)
        submission.choices.set(choices)

    return redirect(
        "onlinecourse:show_exam_result",
        course_id=course.id,
        submission_id=submission.id,
    )


@login_required
def show_exam_result(request, course_id, submission_id):
    """Evaluate a Submission, compute score/percentage, and render the exam result page."""
    course = get_object_or_404(Course, pk=course_id)
    submission = get_object_or_404(
        Submission,
        pk=submission_id,
        enrollment__course=course,
        enrollment__user=request.user,
    )

    selected_ids = list(submission.choices.values_list("id", flat=True))
    questions = course.question_set.prefetch_related("choice_set").all()

    total_grade = 0
    possible_grade = 0
    question_results = []

    for question in questions:
        possible_grade += question.grade
        question_selected_ids = list(
            question.choice_set.filter(id__in=selected_ids).values_list("id", flat=True)
        )
        is_correct = question.is_get_score(question_selected_ids)
        earned = question.grade if is_correct else 0
        total_grade += earned
        question_results.append(
            {
                "question": question,
                "is_correct": is_correct,
                "earned": earned,
                "selected_ids": set(question_selected_ids),
            }
        )

    score = int((total_grade / possible_grade) * 100) if possible_grade > 0 else 0
    passed = score >= 80

    context = {
        "course": course,
        "submission": submission,
        "selected_ids": selected_ids,
        "question_results": question_results,
        "total_grade": total_grade,
        "possible_grade": possible_grade,
        "grade": score,
        "passed": passed,
    }
    return render(request, "onlinecourse/exam_result_bootstrap.html", context)
