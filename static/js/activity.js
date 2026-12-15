const activityFilters = document.querySelector(".activity-filters[data-collapse-mobile]");
if (activityFilters && window.matchMedia("(max-width: 760px)").matches) {
  activityFilters.open = false;
}
