# ReviewCommentUpdate

At least one of `content` and `attachments` is required.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**content** | **str** | Comment text in Markdown. Omit to leave the content unchanged. | [optional] 
**attachments** | **List[str]** | Hashes of files uploaded earlier to the same project with the attachment API (see &#x60;POST /attachment/{code}&#x60;). When provided, replaces the current attachment list; an empty array removes all attachments. Omit to leave attachments unchanged. | [optional] 

## Example

```python
from qase.api_client_v1.models.review_comment_update import ReviewCommentUpdate

# TODO update the JSON string below
json = "{}"
# create an instance of ReviewCommentUpdate from a JSON string
review_comment_update_instance = ReviewCommentUpdate.from_json(json)
# print the JSON string representation of the object
print(ReviewCommentUpdate.to_json())

# convert the object into a dict
review_comment_update_dict = review_comment_update_instance.to_dict()
# create an instance of ReviewCommentUpdate from a dict
review_comment_update_from_dict = ReviewCommentUpdate.from_dict(review_comment_update_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


